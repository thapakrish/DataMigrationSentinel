#!/bin/bash
# Run terraform destroy using default AWS credentials
set -euo pipefail
cd "$(dirname "$0")"
terraform destroy "$@"
