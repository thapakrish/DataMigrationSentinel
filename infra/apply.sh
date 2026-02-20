#!/bin/bash
# Run terraform apply using default AWS credentials
set -euo pipefail
cd "$(dirname "$0")"
terraform apply "$@"
