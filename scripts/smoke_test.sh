#!/usr/bin/env sh
set -eu

base_url="${HYDRADB_URL:-http://localhost:8000}"
curl --fail --silent "$base_url/health"
curl --fail --silent "$base_url/ready"
