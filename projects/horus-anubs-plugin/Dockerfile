FROM node:22-alpine
WORKDIR /app
# Both MCP runtimes use the same checked-in dependency lock.
COPY sites-runtime/package.json sites-runtime/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund
COPY server.js timeline-dates.js ./
COPY sites-runtime/src/pubmed-metadata.js sites-runtime/src/trial-metadata.js ./sites-runtime/src/
ENV NODE_ENV=production
EXPOSE 8787
CMD ["node", "server.js"]
