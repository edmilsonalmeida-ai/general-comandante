"""
MissionExecutor — executor genérico de missões da Colônia (GENERAL).
Padrão Goku abstrato: organizar → pesquisar → debater → executar → verificar
+ saída automática quando necessário.

Regras:
- Zero dados escolares / HÓRUS clínico.
- Chamadas reais de modelo somente via adaptadores + BudgetLedger.
- Checkpoints e retomada.
- Mensagens bidirecionais (pergunta / contestação / delegação / revisão).
- Não simula resultados de chamadas pagas.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol

from core.budget.ledger import BudgetLedger, DEFAULT_CEILING_USD
from core.di.container import Container


class Phase(str, Enum):
    ORGANIZAR = "organizar"
    PESQUISAR = "pesquisar"
    DEBATER = "debater"
    EXECUTAR = "executar"
    VERIFICAR = "verificar"
    SAIDA = "saida"


class MissionStatus(str, Enum):
    RECEBIDA = "recebida"
    EM_LAB = "em_laboratorio"
    EM_OPERACAO = "em_operacao"
    CONCLUIDA_LAB = "concluida_lab"
    CONCLUIDA = "concluida"
    BLOQUEADA = "bloqueada"
    FALHA = "falha"
    AGUARDANDO_HUMANO = "aguardando_humano"


@dataclass
class Message:
    role: str  # agent | coordinator | human | system
    content: str
    agent_id: Optional[str] = None
    kind: str = "info"  # info | question | contestation | delegation | review
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class Checkpoint:
    phase: str
    status: str
    data: Dict[str, Any]
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class MissionState:
    mission_id: str
    descricao: str
    status: str = MissionStatus.RECEBIDA.value
    ambiente: str = "laboratorio"  # laboratorio | externo
    fases: Dict[str, Any] = field(default_factory=dict)
    messages: List[Dict[str, Any]] = field(default_factory=list)
    checkpoints: List[Dict[str, Any]] = field(default_factory=list)
    budget_snapshot: Dict[str, Any] = field(default_factory=dict)
    bloqueios: List[str] = field(default_factory=list)
    resultado: Dict[str, Any] = field(default_factory=dict)
    criada_em: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    atualizada_em: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    modo: str = "goku"


class ModelAdapter(Protocol):
    """Contrato de adaptador de modelo (GPT / DeepSeek)."""

    name: str

    def estimate_max_cost(
        self, prompt_tokens: int, max_output_tokens: int
    ) -> Optional[float]:
        """Retorna custo máximo estimado em USD ou None se desconhecido."""
        ...

    def call(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 1024,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        """
        Executa chamada real.
        Deve retornar dict com:
          - ok: bool
          - content: str | None
          - model: str
          - usage: {prompt_tokens, completion_tokens, total_tokens}
          - cost_usd: float | None
          - raw_id: str | None
          - error: str | None
        Nunca inventa conteúdo se a chamada falhar.
        """
        ...


class StubAdapter:
    """Adaptador seguro: nunca chama API. Usado em testes offline."""

    name = "stub"

    def estimate_max_cost(self, prompt_tokens: int, max_output_tokens: int) -> Optional[float]:
        return 0.0

    def call(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 1024,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        return {
            "ok": False,
            "content": None,
            "model": "stub",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "cost_usd": 0.0,
            "raw_id": None,
            "error": "STUB_ADAPTER: chamada real desabilitada (modo offline/teste).",
        }


class MissionExecutor:
    """
    Executor genérico.
    A entrega da missão é a autorização para as fases de laboratório.
    Chamadas pagas exigem reserva de orçamento + adaptador real.
    """

    def __init__(
        self,
        ledger: Optional[BudgetLedger] = None,
        adapters: Optional[Dict[str, ModelAdapter]] = None,
        state_dir: Optional[Path] = None,
        container: Optional[Container] = None,
    ):
        self.ledger = ledger or BudgetLedger()
        self.adapters = adapters or {"stub": StubAdapter()}
        self.state_dir = state_dir or Path("estado") / "missions"
        self.container = container or Container()
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _path(self, mission_id: str) -> Path:
        return self.state_dir / f"{mission_id}.json"

    def save(self, state: MissionState) -> None:
        state.atualizada_em = self._now()
        path = self._path(state.mission_id)
        path.write_text(
            json.dumps(asdict(state), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self, mission_id: str) -> Optional[MissionState]:
        path = self._path(mission_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return MissionState(**data)

    def add_message(self, state: MissionState, msg: Message) -> None:
        state.messages.append(asdict(msg))

    def checkpoint(self, state: MissionState, phase: str, data: Dict[str, Any]) -> None:
        cp = Checkpoint(phase=phase, status=state.status, data=data)
        state.checkpoints.append(asdict(cp))
        self.save(state)

    def receber_missao(
        self,
        descricao: str,
        contexto: Optional[Dict[str, Any]] = None,
        mission_id: Optional[str] = None,
        allow_external: bool = True,
    ) -> MissionState:
        """
        Ponto de entrada único (padrão Goku).
        Executa fases de laboratório. Avalia saída.
        Não executa chamadas pagas automaticamente aqui.
        """
        mid = mission_id or f"missao-{uuid.uuid4().hex[:12]}"
        state = MissionState(mission_id=mid, descricao=descricao)
        state.status = MissionStatus.EM_LAB.value
        state.budget_snapshot = self.ledger.snapshot()
        self.add_message(
            state,
            Message(role="system", content=f"Missão recebida: {descricao}", kind="info"),
        )
        self.save(state)

        # Fases de laboratório (sem custo)
        state.fases[Phase.ORGANIZAR.value] = self._organizar(descricao, contexto)
        self.checkpoint(state, Phase.ORGANIZAR.value, state.fases[Phase.ORGANIZAR.value])

        state.fases[Phase.PESQUISAR.value] = self._pesquisar(contexto or {})
        self.checkpoint(state, Phase.PESQUISAR.value, state.fases[Phase.PESQUISAR.value])

        state.fases[Phase.DEBATER.value] = self._debater(state.fases[Phase.PESQUISAR.value])
        self.checkpoint(state, Phase.DEBATER.value, state.fases[Phase.DEBATER.value])

        state.fases[Phase.EXECUTAR.value] = self._executar_lab(contexto or {})
        self.checkpoint(state, Phase.EXECUTAR.value, state.fases[Phase.EXECUTAR.value])

        state.fases[Phase.VERIFICAR.value] = self._verificar(state.fases[Phase.EXECUTAR.value])
        self.checkpoint(state, Phase.VERIFICAR.value, state.fases[Phase.VERIFICAR.value])

        avaliacao = self._avaliar_saida(state)
        state.fases[Phase.SAIDA.value] = avaliacao

        if avaliacao.get("necessario") and allow_external:
            state.ambiente = "externo"
            state.status = MissionStatus.EM_OPERACAO.value
            state.modo = "goku"
            self.add_message(
                state,
                Message(
                    role="system",
                    content="Saída automática do laboratório (modo Goku). Continuação exige adaptadores + orçamento.",
                    kind="info",
                ),
            )
        else:
            state.status = MissionStatus.CONCLUIDA_LAB.value
            self.add_message(
                state,
                Message(role="system", content="Missão concluída no laboratório.", kind="info"),
            )

        state.budget_snapshot = self.ledger.snapshot()
        self.save(state)
        return state

    def _organizar(self, descricao: str, contexto: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "escopo": descricao,
            "contexto_chaves": list((contexto or {}).keys()),
            "agentes_planejados": [
                "pesquisador_normativo",
                "pesquisador_jurisprudencia",
                "calculista",
                "contestador",
                "revisor",
            ],
            "status": "organizado",
        }

    def _pesquisar(self, contexto: Dict[str, Any]) -> Dict[str, Any]:
        # Fase de laboratório: apenas inventário de fontes planejadas (sem chamada externa)
        fontes_planejadas = [
            "legislacao_municipal_primavera_do_leste",
            "comarca_local",
            "TJMT",
            "STJ",
            "STF",
            "referencial_barroso_publico",
        ]
        return {
            "fontes_planejadas": fontes_planejadas,
            "lacunas_declaradas": [
                "textos integrais e vigência precisam de coleta oficial",
                "jurisprudência contrária deve ser buscada explicitamente",
            ],
            "status": "pesquisado_lab",
        }

    def _debater(self, pesquisa: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "consenso": [
                "Priorizar fontes oficiais e inteiro teor",
                "Não presumir direito sem base normativa + jurisprudencial",
                "Registrar divergências e decisões contrárias",
            ],
            "divergencias": [],
            "status": "debatido",
        }

    def _executar_lab(self, contexto: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "acoes_lab": ["montar_plano_de_coleta", "definir_hipoteses_anonimizadas"],
            "chamadas_pagas": 0,
            "status": "executado_lab",
            "aviso": "Nenhuma chamada paga executada nesta fase.",
        }

    def _verificar(self, execucao: Dict[str, Any]) -> Dict[str, Any]:
        problemas = []
        if execucao.get("chamadas_pagas", 0) > 0 and not execucao.get("recibos"):
            problemas.append("chamadas sem recibo")
        return {
            "ok": len(problemas) == 0,
            "problemas": problemas,
            "status": "verificado",
        }

    def _avaliar_saida(self, state: MissionState) -> Dict[str, Any]:
        motivos = []
        # Missão jurídica real precisa de coleta externa → saída necessária
        if "jurid" in state.descricao.lower() or "legisl" in state.descricao.lower():
            motivos.append("Missão funcional requer coleta oficial externa")
        if not state.fases.get(Phase.VERIFICAR.value, {}).get("ok", True):
            motivos.append("Verificação encontrou problemas")
        return {"necessario": len(motivos) > 0, "motivos": motivos}

    def chamar_modelo(
        self,
        state: MissionState,
        adapter_name: str,
        messages: List[Dict[str, str]],
        max_tokens: int = 1024,
        max_cost_usd: Optional[float] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        """
        Chamada real (ou stub) com reserva de orçamento.
        Bloqueia se adaptador ausente, custo desconhecido ou saldo insuficiente.
        """
        if adapter_name not in self.adapters:
            result = {
                "ok": False,
                "error": f"adapter_not_found:{adapter_name}",
                "blocked": True,
            }
            state.bloqueios.append(result["error"])
            self.save(state)
            return result

        adapter = self.adapters[adapter_name]
        # Estimativa de tokens grosseira se não fornecida
        approx_in = sum(len(m.get("content", "").split()) for m in messages) * 2
        estimated = adapter.estimate_max_cost(approx_in, max_tokens)

        if max_cost_usd is None:
            max_cost_usd = estimated

        if max_cost_usd is None:
            result = {
                "ok": False,
                "error": "max_cost_unknown",
                "blocked": True,
                "message": "Bloqueado: custo máximo desconhecido.",
            }
            state.bloqueios.append("max_cost_unknown")
            self.save(state)
            return result

        reservation = self.ledger.reserve(
            provider=adapter_name,
            model=getattr(adapter, "model", adapter_name),
            max_cost_usd=float(max_cost_usd),
            estimated_tokens_in=approx_in,
            estimated_tokens_out=max_tokens,
            notes=f"mission={state.mission_id}",
        )
        if not reservation.get("ok"):
            state.bloqueios.append(reservation.get("reason", "budget_block"))
            self.save(state)
            return {"ok": False, "blocked": True, **reservation}

        call_id = reservation["call_id"]
        try:
            response = adapter.call(messages, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:  # noqa: BLE001
            self.ledger.release(call_id, reason=f"exception:{type(exc).__name__}")
            result = {"ok": False, "error": str(exc), "call_id": call_id}
            state.bloqueios.append(str(exc))
            self.save(state)
            return result

        if not response.get("ok"):
            self.ledger.release(call_id, reason=response.get("error", "call_failed"))
            state.bloqueios.append(response.get("error", "call_failed"))
            self.save(state)
            return {**response, "call_id": call_id, "blocked": True}

        cost = response.get("cost_usd")
        if cost is None:
            # Custo real desconhecido → libera e bloqueia para não consumir às cegas
            self.ledger.release(call_id, reason="actual_cost_unknown")
            result = {
                "ok": False,
                "error": "actual_cost_unknown",
                "blocked": True,
                "call_id": call_id,
                "message": "Bloqueado: custo real da chamada desconhecido.",
            }
            state.bloqueios.append("actual_cost_unknown")
            self.save(state)
            return result

        self.ledger.consume(
            call_id,
            actual_cost_usd=float(cost),
            actual_tokens_in=(response.get("usage") or {}).get("prompt_tokens"),
            actual_tokens_out=(response.get("usage") or {}).get("completion_tokens"),
        )
        state.budget_snapshot = self.ledger.snapshot()
        self.add_message(
            state,
            Message(
                role="agent",
                agent_id=adapter_name,
                content=response.get("content") or "",
                kind="review",
            ),
        )
        self.save(state)
        return {**response, "call_id": call_id, "blocked": False}

    def retomar(self, mission_id: str) -> Optional[MissionState]:
        """Retoma missão a partir do último checkpoint."""
        state = self.load(mission_id)
        if state is None:
            return None
        self.add_message(
            state,
            Message(role="system", content="Retomada a partir de checkpoint.", kind="info"),
        )
        state.budget_snapshot = self.ledger.snapshot()
        self.save(state)
        return state
