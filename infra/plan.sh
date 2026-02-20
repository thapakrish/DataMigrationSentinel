#!/bin/bash
# Run terraform plan using default AWS credentials
set -euo pipefail
cd "$(dirname "$0")"
terraform plan "$@"
