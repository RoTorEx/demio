.DEFAULT_GOAL := build
CARGO_TARGET_DIR ?= $(HOME)/construction_side/demio/target
INSTALL_DIR ?= $(HOME)/.toolbelt/demio
export CARGO_TARGET_DIR

.PHONY: build-cli build-overlay
.PHONY: install build test lint fmt check run package smoke-install install-local release release-push
install:
	cargo fetch --locked
build: build-cli build-overlay

build-cli:
	cargo build --release --locked
build-overlay:
	@mkdir -p "$(CARGO_TARGET_DIR)/release"
	xcrun swiftc demio-overlay/Overlay.swift demio-overlay/NativeInput.swift -o "$(CARGO_TARGET_DIR)/release/demio-overlay" -framework AppKit -framework Carbon -framework ApplicationServices -target arm64-apple-macosx14.0
lint:
	cargo fmt --all -- --check
	cargo clippy --locked --all-targets -- -D warnings
fmt:
	cargo fmt --all
test:
	cargo test --locked
	python3 tests/settings.py "$(CARGO_TARGET_DIR)/release/demio"
	python3 tests/mcp.py "$(CARGO_TARGET_DIR)/release/demio"
	python3 tests/cli.py "$(CARGO_TARGET_DIR)/release/demio"
	python3 tests/selector.py "$(CARGO_TARGET_DIR)/release/demio"
	python3 tests/demos.py "$(CARGO_TARGET_DIR)/release/demio"
	python3 -B -m unittest discover -s examples/browser/tests
check: lint build test
	sh -n scripts/install.sh
	sh -n scripts/release-push.sh
	python3 -c 'import ast,pathlib; [ast.parse(p.read_text()) for p in list(pathlib.Path("scripts").glob("*.py"))+list(pathlib.Path("examples").rglob("*.py"))+list(pathlib.Path("tests").glob("*.py"))]'
run: build
	"$(CARGO_TARGET_DIR)/release/demio"
package: build
	python3 scripts/package.py
smoke-install: package
	python3 tests/install.py "$(CARGO_TARGET_DIR)/../dist"
install-local: package
	sh scripts/install.sh --dir "$(INSTALL_DIR)" --archive "$(CARGO_TARGET_DIR)/../dist/demio-v$$(sed -n 's/^version = "\(.*\)"/\1/p' demio-cli/Cargo.toml)-aarch64-apple-darwin.tar.gz"
release:
	python3 scripts/release.py
release-push:
	sh scripts/release-push.sh

.PHONY: smoke-ui smoke-terminal
smoke-ui: build
	python3 tests/native.py "$(CARGO_TARGET_DIR)/release/demio-overlay"

smoke-terminal: build
	python3 tests/terminal_native.py "$(CARGO_TARGET_DIR)/release/demio"
