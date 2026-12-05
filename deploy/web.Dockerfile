FROM node:24-bookworm-slim
RUN corepack enable && corepack prepare pnpm@10.32.1 --activate
WORKDIR /app
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web/ ./
RUN pnpm build && ! grep -rlE "MOCK download|antibocor-mock-ai" dist
ENV NODE_ENV=production
CMD ["./node_modules/.bin/srvx", "serve", "--prod", "--entry", "./dist/server/server.js", "--static", "../client", "--host", "127.0.0.1", "--port", "13081"]
