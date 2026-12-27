FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
ARG VITE_API_BASE_URL
RUN test -n "$VITE_API_BASE_URL"
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine AS runtime

ARG VITE_API_BASE_URL
COPY nginx.conf /etc/nginx/conf.d/default.conf
RUN set -eu; \
    if [ "$VITE_API_BASE_URL" = "/api/v1" ] || [ "$VITE_API_BASE_URL" = "/api/v1/" ]; then \
      API_ORIGIN=""; \
    elif printf '%s' "$VITE_API_BASE_URL" | grep -Eq '^https://[A-Za-z0-9.-]+\\.[A-Za-z]{2,}(:[0-9]{1,5})?(/[^?#]*)?$'; then \
      API_ORIGIN="$(printf '%s' "$VITE_API_BASE_URL" | sed -E 's#^(https://[^/]+)(/.*)?$#\\1#')"; \
    else \
      echo "VITE_API_BASE_URL must be /api/v1 for same-origin or a valid HTTPS API URL" >&2; exit 1; \
    fi; \
    sed -i "s|__API_ORIGIN__|$API_ORIGIN|g" /etc/nginx/conf.d/default.conf; \
    ! grep -q '__API_ORIGIN__' /etc/nginx/conf.d/default.conf; \
    ! grep -q "connect-src 'self' https:\"" /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
