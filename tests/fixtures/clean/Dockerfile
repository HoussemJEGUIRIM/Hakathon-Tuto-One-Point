FROM node:22.11-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev

FROM node:22.11-alpine
RUN apk add --no-cache tini
WORKDIR /app
COPY --from=build /app /app
USER node
CMD ["node", "server.js"]
