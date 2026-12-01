#!/usr/bin/env bash
set -euo pipefail

chart="${1:-.}"
manifest="$(helm template moonin-platform "$chart" --namespace moonin)"
images="$(ruby -ryaml -e '
  images = []
  walk = lambda do |node|
    case node
    when Hash
      node.each do |key, value|
        if key == "image" && value.is_a?(String)
          images << value
        else
          walk.call(value)
        end
      end
    when Array
      node.each { |item| walk.call(item) }
    end
  end
  walk.call(YAML.load_stream(STDIN.read))
  abort "No images found in rendered chart" if images.empty?
  puts images.uniq.sort
' <<< "$manifest")"

while IFS= read -r image; do
  printf 'Checking %s\n' "$image"
  docker buildx imagetools inspect --raw "$image" | jq -e '
    [.manifests[]? | select(.platform.os == "linux") | .platform.architecture]
    | (index("amd64") != null and index("arm64") != null)
  ' >/dev/null || { printf 'Missing Linux amd64 or arm64 manifest: %s\n' "$image" >&2; exit 1; }
done <<< "$images"
