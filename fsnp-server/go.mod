module github.com/pdabel/fs-uae-launcher/fsnp-server

go 1.22

// The compiler every build uses: Go 1.22 is out of support, so `go` above is
// only the language minimum. Keep GO_VERSION in fsnp-server/Makefile and the
// golang tag in fsnp-server/Dockerfile on the same minor release.
toolchain go1.27.5
