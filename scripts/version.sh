#!/bin/bash
set -euo pipefail

readonly manifest=wicks/package.blood
readonly field='^[[:blank:]]*version: "([^"]+)"$'
readonly plugin_manifest=.agents/.codex-plugin/plugin.json
readonly plugin_field='^  "version": "[^"]*",$'
readonly format='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'

log() {
	printf '{"time":"%s","level":"error","file":"version.sh","line":%s,"func":"main","msg":"%s"}\n' \
		"$(date -u +%FT%TZ)" "${BASH_LINENO[0]}" "$1" >&2
}

trap 'log "Version command failed"' ERR
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
line=$(grep -E "$field" "$manifest")
if [[ ! "$line" =~ $field || ! "${BASH_REMATCH[1]}" =~ $format ]]; then
	log "package.blood must declare one X.Y.Z version"
	exit 1
fi
version=$(printf '%s\n' "$line" | cut -d '"' -f 2)

case "${1:-}" in
--check-tag)
	if [[ "${RELEASE_TAG:-}" != "v$version" ]]; then
		log "Release tag does not match package.blood"
		exit 1
	fi
	;;
"")
	if [[ -n "${V:-}" ]]; then
		if [[ ! "$V" =~ $format ]]; then
			log "V must be X.Y.Z without leading zeros"
			exit 2
		fi
		sed -i -E "s/$field/    version: \"$V\"/" "$manifest"
		sed -i -E "s/$plugin_field/  \"version\": \"$V\",/" "$plugin_manifest"
		version=$V
	fi
	printf '%s\n' "$version"
	;;
*)
	printf 'Usage: %s [--check-tag]\n' "${0##*/}" >&2
	exit 2
	;;
esac
