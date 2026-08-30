# Click to Clip — web app (Next.js 14)
# The API proxy target is a BUILD ARG: rewrites are baked in at build time.
# Default points at the compose service name `api`.
FROM node:20-alpine AS deps
WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci

FROM node:20-alpine AS build
WORKDIR /app
ARG C2C_API_URL=http://api:8000
ENV C2C_API_URL=$C2C_API_URL
COPY --from=deps /app/node_modules ./node_modules
COPY apps/web/next.config.mjs apps/web/tsconfig.json apps/web/tailwind.config.ts \
     apps/web/postcss.config.mjs apps/web/.eslintrc.json ./
COPY apps/web/public ./public
COPY apps/web/src ./src
RUN npm run build

FROM node:20-alpine AS run
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app .
EXPOSE 3000
CMD ["npm", "run", "start"]
