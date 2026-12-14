#!/usr/bin/env bash
# Builds + unit-tests the Keycloak provider(s) in a Maven container (no local Maven needed).
# Output: providers/branding/target/awgment-keycloak-branding.jar
set -euo pipefail
cd "$(dirname "$0")/../providers/branding"
docker run --rm -v "$PWD":/src -v awgment-m2:/root/.m2 -w /src maven:3.9-eclipse-temurin-21 \
  mvn -B -q -Duser.home=/root verify "$@"
ls -l target/awgment-keycloak-branding.jar
