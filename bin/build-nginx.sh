#!/usr/bin/env bash

# Rebuilds the distribution's nginx source package with a working
# ssl_cert_cb_yield patch and writes the nginx and nginx-common packages to the
# directory given as the first argument. See vendor/nginx/patches/ssl_cert_cb_yield.patch
# for why.

set -euo pipefail

out_dir="$1"
patch_file="$2"

export DEBIAN_FRONTEND=noninteractive
export QUILT_PATCHES=debian/patches

sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/ubuntu.sources
apt-get update
apt-get install -y --no-install-recommends ca-certificates devscripts dpkg-dev quilt
apt-get build-dep -y nginx

work_dir="$(mktemp -d)"
cd "${work_dir}"
apt-get source nginx
cd nginx-*/

# apt-get source unpacks with the patches applied.
quilt pop -a -q
cp "${patch_file}" debian/patches/nginx-ssl_cert_cb_yield.patch
quilt push -a -q --fuzz=0

# The patch must handle yielding in ngx_ssl_handshake(), where the distribution's
# copy no longer does.
awk '
    /^ngx_ssl_handshake\(/ { in_handshake = 1; next }
    /^[a-z_]+\(/ { in_handshake = 0 }
    in_handshake && /SSL_ERROR_WANT_X509_LOOKUP/ { found = 1 }
    END { exit !found }
' src/event/ngx_event_openssl.c || {
    echo "ssl_cert_cb_yield.patch did not apply to ngx_ssl_handshake()" >&2
    exit 1
}

quilt pop -a -q

# dch signs the changelog entry with DEBEMAIL, as "Name <email>".
DEBEMAIL="${NGINX_PACKAGER:?}" \
    dch --local +ceryx "Handle certificate callback yielding in ngx_ssl_handshake()."
DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" dpkg-buildpackage -b -uc -us

mkdir -p "${out_dir}"
cp ../nginx_*.deb ../nginx-common_*.deb "${out_dir}/"
rm -rf "${work_dir}"
