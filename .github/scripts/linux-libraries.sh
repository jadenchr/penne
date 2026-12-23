#!/bin/bash
# System libraries Blender needs on GitHub's Linux machines.
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y -qq libxrender1 libxi6 libxkbcommon0 libsm6 libice6 libxxf86vm1 libxfixes3 libgl1 libegl1 >/dev/null
