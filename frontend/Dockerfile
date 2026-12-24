# ---------------------------------------------------------------
# TaskFlow web image, built in two stages:
#   1. "build": Node compiles the React app into static files.
#   2. "serve": a tiny nginx image serves those files and forwards
#      /api requests to the backend container.
# The final image contains no Node.js and no source code.
# ---------------------------------------------------------------

# ---------- Stage 1: build ----------
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---------- Stage 2: serve ----------
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
