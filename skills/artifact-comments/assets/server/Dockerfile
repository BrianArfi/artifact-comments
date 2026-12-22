# artifact-comments self-hosted server.
# Build from the skill folder (skills/artifact-comments), so the client script is in the image:
#
#   docker build -f assets/server/Dockerfile -t artifact-comments .
#   docker run -p 8787:8787 -v ac-data:/data \
#     -e ARTIFACT_COMMENTS_TOKEN=change-me \
#     -e ALLOWED_ORIGINS=https://docs.example.com \
#     artifact-comments
#
# Mount a folder of pages at /site and add "--static /site" to serve them too.
FROM node:22-alpine

WORKDIR /app
COPY assets/artifact-comments.js assets/artifact-comments.js
COPY assets/server/server.mjs assets/server/package.json assets/server/

RUN mkdir -p /data && chown node:node /data
USER node
VOLUME /data
EXPOSE 8787

ENTRYPOINT ["node", "--no-warnings=ExperimentalWarning", "assets/server/server.mjs", "--host", "0.0.0.0", "--port", "8787", "--db", "/data/comments.db"]
