#!/bin/bash
# Version bump script for HoppyBrew
# Usage: ./scripts/bump-version.sh [major|minor|patch]

set -e

VERSION_FILE="VERSION"
BUMP_TYPE="${1:-patch}"

if [[ ! -f "$VERSION_FILE" ]]; then
    echo "Error: VERSION file not found"
    exit 1
fi

CURRENT_VERSION=$(cat "$VERSION_FILE" | tr -d '[:space:]')
echo "Current version: $CURRENT_VERSION"

# Parse version components
IFS='.' read -r MAJOR MINOR PATCH <<< "$CURRENT_VERSION"

case "$BUMP_TYPE" in
    major)
        MAJOR=$((MAJOR + 1))
        MINOR=0
        PATCH=0
        ;;
    minor)
        MINOR=$((MINOR + 1))
        PATCH=0
        ;;
    patch)
        PATCH=$((PATCH + 1))
        ;;
    *)
        echo "Error: Invalid bump type. Use: major, minor, or patch"
        exit 1
        ;;
esac

NEW_VERSION="$MAJOR.$MINOR.$PATCH"
echo "New version: $NEW_VERSION"

# Update VERSION file
echo "$NEW_VERSION" > "$VERSION_FILE"

# Update root package.json
if [[ -f "package.json" ]]; then
    sed -i "s/\"version\": \"$CURRENT_VERSION\"/\"version\": \"$NEW_VERSION\"/" package.json
    echo "Updated package.json"
fi

# Update frontend package.json
if [[ -f "services/nuxt3-shadcn/package.json" ]]; then
    sed -i "s/\"version\": \"$CURRENT_VERSION\"/\"version\": \"$NEW_VERSION\"/" services/nuxt3-shadcn/package.json
    echo "Updated services/nuxt3-shadcn/package.json"
fi

# Update backend VERSION (read by the FastAPI app via app_version.py)
if [[ -f "services/backend/VERSION" ]]; then
    echo "$NEW_VERSION" > "services/backend/VERSION"
    echo "Updated services/backend/VERSION"
fi

# Update the pinned image tag in the self-hosting example (#355); the release
# workflow refuses a tag whose example file pins another version.
if [[ -f "docker-compose.example.yml" ]]; then
    sed -i "s/\${HOPPYBREW_TAG:-$CURRENT_VERSION}/\${HOPPYBREW_TAG:-$NEW_VERSION}/" docker-compose.example.yml
    echo "Updated docker-compose.example.yml"
fi

echo ""
echo "Version bumped to $NEW_VERSION"
echo ""
echo "Next steps:"
echo "  1. Update CHANGELOG.md with release notes"
echo "  2. Commit: git commit -am 'chore: bump version to $NEW_VERSION'"
echo "  3. Tag: git tag v$NEW_VERSION"
echo "  4. Push: git push origin main --tags"
