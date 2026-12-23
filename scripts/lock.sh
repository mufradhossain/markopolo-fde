#!/usr/bin/env sh
# Regenerate requirements.txt and requirements-dev.txt from pyproject.toml.
#
#   sh scripts/lock.sh
#
# Needs Docker. Read the diff before committing the result: this is the moment
# where a new version of a dependency enters the project.
set -eu
cd "$(dirname "$0")/.."

IMAGE=markopolo-fde-resolve:tmp

echo "Resolving the newest versions that satisfy pyproject.toml ..."
docker build --target resolve --tag "$IMAGE" --quiet .

freeze() {
  docker run --rm "$IMAGE" sh -c \
    "pip install --quiet --disable-pip-version-check '$1' \
     && pip freeze --disable-pip-version-check | grep -vi '^markopolo'"
}

freeze . > requirements.txt
freeze '.[dev]' > requirements-dev.txt

docker image rm "$IMAGE" > /dev/null
echo "Wrote requirements.txt and requirements-dev.txt. Review the diff before committing."
