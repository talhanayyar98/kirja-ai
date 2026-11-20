# Frontend image: builds the Next.js app, then serves it with the minimal standalone server.

FROM node:24-slim AS build
WORKDIR /app
# Next.js sends anonymous usage telemetry by default. This project sends nothing it
# does not have to.
ENV NEXT_TELEMETRY_DISABLED=1

# Dependencies get their own layer, so editing code does not reinstall them.
# npm ci installs exactly what package-lock.json lists, or fails.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# NEXT_PUBLIC_ values are inlined into the browser bundle during `next build`, so the API
# URL must be known now, not when the container starts.
ARG NEXT_PUBLIC_API_URL
RUN test -n "$NEXT_PUBLIC_API_URL" || (echo "The NEXT_PUBLIC_API_URL build argument is required" >&2 && exit 1)
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM node:24-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# The standalone server does not serve public/ or .next/static on its own; they are
# copied next to it, as the Next.js `output: "standalone"` docs describe.
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public

# Run as the unprivileged user that ships with the Node image.
USER node
EXPOSE 3000
CMD ["node", "server.js"]
