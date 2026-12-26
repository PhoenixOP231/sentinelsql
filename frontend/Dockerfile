# syntax=docker/dockerfile:1.7

# ---- Stage 1: Dependencies ----
FROM node:24-alpine AS deps

RUN apk add --no-cache libc6-compat

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

# ---- Stage 2: Build (Next.js output: "standalone") ----
FROM node:24-alpine AS builder

WORKDIR /app

ARG BACKEND_INTERNAL_URL=http://backend:8000
ARG NEXT_PUBLIC_APP_NAME=SentinelSQL

ENV NEXT_TELEMETRY_DISABLED=1 \
    BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL} \
    NEXT_PUBLIC_APP_NAME=${NEXT_PUBLIC_APP_NAME}

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Ensure /app/public exists so the runner COPY succeeds even if unused.
RUN mkdir -p /app/public \
    && npm run build

# ---- Stage 3: Minimal non-root runtime ----
FROM node:24-alpine AS runner

WORKDIR /app

ARG BACKEND_INTERNAL_URL=http://backend:8000
ARG NEXT_PUBLIC_APP_NAME=SentinelSQL

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0 \
    BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL} \
    NEXT_PUBLIC_APP_NAME=${NEXT_PUBLIC_APP_NAME}

RUN addgroup --system --gid 10001 nodejs \
    && adduser --system --uid 10001 --ingroup nodejs --no-create-home --shell /sbin/nologin nextjs

COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

RUN mkdir -p /app/.next/cache \
    && chown -R nextjs:nodejs /app/.next/cache

USER nextjs

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD node -e "fetch('http://127.0.0.1:3000/').then(r => process.exit(r.status < 500 ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", "server.js"]
