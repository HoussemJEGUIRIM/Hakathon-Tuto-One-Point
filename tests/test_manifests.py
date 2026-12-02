"""Tests of dependency manifest parsing."""

import pytest

from auditor.explore.manifests import ManifestParser, parse_pep508
from auditor.explore.models import FileKind, SourceFile


def manifest(path, content):
    """Return a manifest source file."""
    return SourceFile(path=path, kind=FileKind.MANIFEST, size_bytes=len(content), is_text=True,
                      content=content)


@pytest.fixture
def parser():
    """Provide a manifest parser."""
    return ManifestParser()


def test_package_json(parser):
    content = '{"dependencies": {"express": "^4.17.1", "cors": "*"}, "devDependencies": {"jest": "29"}}'
    result = parser.parse(manifest("web/package.json", content), {"package.json"})
    assert result.ecosystem == "npm"
    assert result.dependencies == {"express": "^4.17.1", "cors": "*"}
    assert result.dev_dependencies == {"jest": "29"}
    assert not result.has_lockfile and result.error is None


@pytest.mark.parametrize("lockfile", ["package-lock.json", "yarn.lock", "pnpm-lock.yaml"])
def test_package_json_lockfile_detection(parser, lockfile):
    result = parser.parse(manifest("package.json", "{}"), {"package.json", lockfile})
    assert result.has_lockfile


def test_invalid_json_is_reported_not_raised(parser):
    result = parser.parse(manifest("package.json", "{not json"), set())
    assert result.error and result.error.startswith("JSONDecodeError")
    assert result.dependencies == {}


def test_requirements(parser):
    content = """
# comment
-r base.txt
--index-url https://example.org/simple
requests==2.31.0
flask >= 2.0 , <3  # inline comment
uvicorn[standard]>=0.23
numpy ; python_version > "3.8"
-e .
"""
    result = parser.parse(manifest("requirements-dev.txt", content))
    assert result.ecosystem == "pypi"
    assert result.dependencies == {
        "requests": "==2.31.0",
        "flask": ">=2.0,<3",
        "uvicorn": ">=0.23",
        "numpy": "",
    }


def test_pyproject_pep621_and_groups(parser):
    content = """
[project]
dependencies = ["httpx>=0.27", "pydantic"]
[project.optional-dependencies]
dev = ["pytest>=8"]
[dependency-groups]
lint = ["ruff"]
"""
    result = parser.parse(manifest("pyproject.toml", content), {"pyproject.toml", "uv.lock"})
    assert result.dependencies == {"httpx": ">=0.27", "pydantic": ""}
    assert result.dev_dependencies == {"pytest": ">=8", "ruff": ""}
    assert result.has_lockfile


def test_pyproject_poetry(parser):
    content = """
[tool.poetry.dependencies]
python = "^3.11"
django = "^5.0"
celery = { version = "^5.3", extras = ["redis"] }
[tool.poetry.group.dev.dependencies]
black = "^24"
"""
    result = parser.parse(manifest("pyproject.toml", content))
    assert result.dependencies == {"django": "^5.0", "celery": "^5.3"}
    assert result.dev_dependencies == {"black": "^24"}


def test_composer_skips_php_and_extensions(parser):
    content = '{"require": {"php": ">=8.1", "ext-json": "*", "monolog/monolog": "^3.0"}, ' \
              '"require-dev": {"phpunit/phpunit": "^10"}}'
    result = parser.parse(manifest("composer.json", content), {"composer.lock"})
    assert result.dependencies == {"monolog/monolog": "^3.0"}
    assert result.dev_dependencies == {"phpunit/phpunit": "^10"}
    assert result.has_lockfile


def test_pom_with_namespace_and_test_scope(parser):
    content = """<?xml version="1.0"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <dependencies>
    <dependency><groupId>org.springframework</groupId><artifactId>spring-core</artifactId>
      <version>5.3.0</version></dependency>
    <dependency><groupId>junit</groupId><artifactId>junit</artifactId>
      <version>4.13</version><scope>test</scope></dependency>
  </dependencies>
</project>"""
    result = parser.parse(manifest("pom.xml", content))
    assert result.dependencies == {"org.springframework:spring-core": "5.3.0"}
    assert result.dev_dependencies == {"junit:junit": "4.13"}


def test_invalid_pom(parser):
    assert parser.parse(manifest("pom.xml", "<project>")).error.startswith("ParseError")


def test_go_mod(parser):
    content = """module example.com/app
go 1.22
require github.com/gin-gonic/gin v1.9.1
require (
    golang.org/x/net v0.20.0 // indirect
    github.com/stretchr/testify v1.8.4
)
"""
    result = parser.parse(manifest("go.mod", content), {"go.mod", "go.sum"})
    assert result.dependencies == {
        "github.com/gin-gonic/gin": "v1.9.1",
        "golang.org/x/net": "v0.20.0",
        "github.com/stretchr/testify": "v1.8.4",
    }
    assert result.has_lockfile


def test_gemfile(parser):
    content = """source "https://rubygems.org"
gem "rails", "~> 7.1"
gem 'puma'
group :development, :test do
  gem "rspec-rails", "~> 6.0"
end
"""
    result = parser.parse(manifest("Gemfile", content))
    assert result.dependencies == {"rails": "~> 7.1", "puma": ""}
    assert result.dev_dependencies == {"rspec-rails": "~> 6.0"}


def test_unsupported_manifest_returns_none(parser):
    assert parser.parse(manifest("build.gradle", "plugins {}")) is None


def test_manifest_without_content_returns_none(parser):
    file = SourceFile(path="package.json", kind=FileKind.MANIFEST, size_bytes=10)
    assert parser.parse(file) is None


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("requests", ("requests", "")),
        ("Django >= 4.2, < 5", ("Django", ">=4.2,<5")),
        ("pkg[extra1,extra2]==1.0", ("pkg", "==1.0")),
        ("pkg ; sys_platform == 'win32'", ("pkg", "")),
        ("", None),
    ],
)
def test_parse_pep508(spec, expected):
    assert parse_pep508(spec) == expected
