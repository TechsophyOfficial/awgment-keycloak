# syntax=docker/dockerfile:1
# UC-KCIMG-01: immutable Keycloak 26.0.5 (Quarkus) image.
# Build-time options are baked in here; runtime options (DB, hostname, proxy,
# credentials) are injected via KC_* environment variables and never stored in the image.

FROM quay.io/keycloak/keycloak:26.0.5 AS builder

ENV KC_DB=postgres \
    KC_HEALTH_ENABLED=true \
    KC_METRICS_ENABLED=true \
    KC_FEATURES_DISABLED=organization

COPY themes/awgment /opt/keycloak/themes/awgment

RUN /opt/keycloak/bin/kc.sh build \
      --db=postgres \
      --health-enabled=true \
      --metrics-enabled=true \
      --features-disabled=organization

FROM quay.io/keycloak/keycloak:26.0.5

COPY --from=builder /opt/keycloak/ /opt/keycloak/

# Non-root (UID 1000 is the stock keycloak user).
USER 1000

# 8080 = HTTP, 9000 = management (/health/*, /metrics)
EXPOSE 8080 9000

ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
CMD ["start", "--optimized"]
