# Builds the fhir-pipes engine from a pinned commit of ohs-foundation/fhir-pipes-rs (tag v0.8.0), not from a
# prebuilt binary. To move to a newer release, change FHIR_PIPES_REF and test the reports profile (see docs/reports.md).
# The locked dependencies of this commit need Rust 1.98 (its .tool-versions says 1.97.1, which fails the build).
FROM rust:1.98-slim AS build
ARG FHIR_PIPES_REF=ea8f835c8ad91dd235db7769133e022cd3c83d4a
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates pkg-config \
    && rm -rf /var/lib/apt/lists/*
RUN git clone https://github.com/ohs-foundation/fhir-pipes-rs.git /src \
    && git -C /src checkout "$FHIR_PIPES_REF" \
    && cargo build --release --locked --manifest-path /src/Cargo.toml

# Same Debian release as the rust image, so the binary finds the glibc it was linked against.
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates postgresql-client \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/target/release/fhir-pipes /usr/local/bin/fhir-pipes
