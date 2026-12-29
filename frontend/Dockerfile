# Frontend image: Next.js production build served by `next start`.
# NEXT_PUBLIC_* values are inlined at build time; they are not secrets and must never
# carry credentials (INV-7).
FROM node:24-alpine AS deps
WORKDIR /srv/frontend
COPY package.json package-lock.json ./
RUN npm ci

FROM node:24-alpine AS build
WORKDIR /srv/frontend
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /srv/frontend/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:24-alpine AS runtime
WORKDIR /srv/frontend
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /srv/frontend/package.json ./package.json
COPY --from=build --chown=app:app /srv/frontend/.next ./.next
COPY --from=build --chown=app:app /srv/frontend/public ./public
COPY --from=build --chown=app:app /srv/frontend/node_modules ./node_modules
USER app
EXPOSE 3000
CMD ["npm", "run", "start"]
