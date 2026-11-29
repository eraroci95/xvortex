FROM node:20-alpine AS build

WORKDIR /app

# Railway passes the service variable VITE_API_URL in as a build argument.
# It is baked into the bundle at build time, so changing it needs a redeploy.
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM caddy:2-alpine

COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
