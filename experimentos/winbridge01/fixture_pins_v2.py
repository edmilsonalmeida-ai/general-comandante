"""Bootstrap only for an empty, disposable Unix-socket PostgreSQL fixture."""


def fixture_pin(admin, host, worker, public, *, epoch, seal, instance, generation):
    # The test harness supplies its own newly created socket and synthetic key.
    if (not admin.info.host.startswith("/") or admin.info.user != "postgres"
            or admin.info.dbname != "general_lab"):
        raise PermissionError("DISPOSABLE_OWNER_REQUIRED")
    admin.execute("""
        INSERT INTO general_lab_queue.executor_pin_v2
          (host,worker,epoch,seal,queue_instance,generation,public_key,active)
        VALUES (%s,%s,%s,%s,%s,%s,%s,TRUE)
    """, (host, worker, epoch, seal, instance, generation, public))
