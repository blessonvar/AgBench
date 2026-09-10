#!/bin/bash
# Copyright (c) Meta Platforms, Inc. and affiliates.
# All rights reserved.
#
# This source code is licensed under the license found in the
# LICENSE file in the root directory of this source tree.


      set -euo pipefail

# 私有缓存失败属于 infrastructure error,必须在旧 score=0 fallback 前退出.
rm -f /logs/verifier/reward.txt
python3 /tests/verifier_assets.py --check

      persist_artifacts() {
        mkdir -p /logs/artifacts || true
if [ -f /app/Graphemes_Sound_Letter_Patterns.docx ]; then
  cp /app/Graphemes_Sound_Letter_Patterns.docx /logs/artifacts/$(basename /app/Graphemes_Sound_Letter_Patterns.docx) || true
fi
      }

      trap persist_artifacts EXIT

      mkdir -p /logs/verifier || true

      if score=$(/opt/venv/bin/python /tests/test_outputs.py); then
        :
      else
        score="0"
      fi

      printf '%s\n' "$score" > /logs/verifier/reward.txt
