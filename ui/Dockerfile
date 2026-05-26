# syntax=docker/dockerfile:1.7

# ---- Builder ----
FROM node:20-alpine AS builder

WORKDIR /build

COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund

COPY . .
RUN npm run build


# ---- Runtime: nginx serving the SPA ----
FROM nginx:1.27-alpine AS runtime

RUN addgroup -S app && adduser -S -G app app

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /build/dist /usr/share/nginx/html

RUN chown -R app:app /usr/share/nginx/html \
    && sed -i 's/user  nginx;/user app;/g' /etc/nginx/nginx.conf

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O - http://127.0.0.1:8080/healthz || exit 1

USER app
