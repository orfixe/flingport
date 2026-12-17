# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Flingport's terminal remote (fling-tui on top of catt) as a container image, for a computer
# without a desktop: a server, a NAS, a Raspberry Pi. Chromecast / Google TV only.
#   docker build -t flingport linux
#   docker run -it --rm --network host flingport            the remote
#   docker run --rm --network host flingport cast <URL>     one command
# --network host is needed: the TV is found by mDNS on the local network.
FROM python:3.13-slim

# less: the remote's "details" key
RUN apt-get update \
 && apt-get install -y --no-install-recommends less \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir catt \
 && useradd --create-home fling

COPY --chmod=755 fling-tui /usr/local/bin/fling

ENV CATT=/usr/local/bin/catt
USER fling
WORKDIR /home/fling
ENTRYPOINT ["fling"]
