#!/bin/sh
set -e
cd /opt/crawler-stack/frontend
/usr/bin/npm run build
/usr/bin/sudo /bin/systemctl restart askmycity-next.service
/bin/sleep 2
/usr/bin/curl -s -o /dev/null -w "/askmycity-next -> HTTP %{http_code}\n" "https://askmycity.duckdns.org/askmycity-next"
