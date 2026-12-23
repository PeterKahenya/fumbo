# syntax=docker/dockerfile:1
# The web image (architecture §8).
#   dev:  dependencies only; Compose bind-mounts the code over /app.
#   prod: the standalone server, run as a non-root user.

FROM node:24-alpine AS base
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

FROM base AS dev
CMD ["npm", "run", "dev"]

FROM base AS build
# Rewrites are fixed when the app is built. Only set it where no gateway sends /api on.
ARG SERVICE_URL=""
COPY . .
RUN npm run build

FROM node:24-alpine AS prod
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build /app/public ./public
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
USER node
CMD ["node", "server.js"]
