FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev
COPY server.js timeline-dates.js ./
COPY sites-runtime/src/pubmed-metadata.js ./sites-runtime/src/pubmed-metadata.js
ENV NODE_ENV=production
EXPOSE 8787
CMD ["npm", "start"]
