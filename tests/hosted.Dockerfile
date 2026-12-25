FROM python:3.12-bookworm
WORKDIR /trial
COPY README.md LICENSE CLAUDE.md ./
COPY scripts scripts
COPY docs docs
COPY plugins/sams plugins/sams
COPY integrations integrations
COPY tests tests
ADD runtime.tgz /opt/runtime/
ENV HOME=/tmp/user PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["nice", "-n", "10", "python3", "-Bu", "-m", "tests.hosted_check"]
