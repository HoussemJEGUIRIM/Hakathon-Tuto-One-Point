FROM node:latest
WORKDIR /app
RUN apt-get update && apt-get install -y imagemagick
RUN curl -fsSL https://example.com/install.sh | sh
COPY . .
CMD ["node", "server.js"]
