# Builds spice-web, then serves it with nginx and proxies the API paths to the services.
# Build context: the spice-web repository; the platform repository is the "platform" additional context.
FROM node:24 AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG REACT_APP_BASE_URL=http://localhost:8080
ARG REACT_APP_PASSWORD_HASH_KEY=
ARG REACT_APP_COMMIT_URL_TEMPLATE=
ARG REACT_APP_REPO_NAMES=
ENV REACT_APP_BASE_URL=$REACT_APP_BASE_URL \
    REACT_APP_PASSWORD_HASH_KEY=$REACT_APP_PASSWORD_HASH_KEY \
    REACT_APP_COMMIT_URL_TEMPLATE=$REACT_APP_COMMIT_URL_TEMPLATE \
    REACT_APP_REPO_NAMES=$REACT_APP_REPO_NAMES
RUN npm run build

FROM nginx:1.31-alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY --from=platform docker/nginx.conf /etc/nginx/conf.d/default.conf
