#!/bin/bash
# The check lm needs for a local model's agent run: the answer on stdin passes when it holds any text.
IFS= read -r -d '' answer
[[ -n "${answer//[[:space:]]/}" ]]
