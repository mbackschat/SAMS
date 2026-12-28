FROM python:3.12-bookworm AS suite
WORKDIR /trial
COPY README.md LICENSE CLAUDE.md ./
COPY .github/workflows .github/workflows
COPY .agents/plugins .agents/plugins
COPY .claude-plugin .claude-plugin
COPY backlog backlog
COPY scripts scripts
COPY docs docs
COPY plugins/sams plugins/sams
COPY integrations integrations
COPY tests tests
ENV HOME=/tmp/user PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["nice", "-n", "10", "python3", "-Bu", "-m", "tests.hosted_suite"]

FROM suite AS t3
ADD runtime.tgz /opt/runtime/
ENV T3CODE_HOME=/tmp/user/t3
CMD ["nice", "-n", "10", "python3", "-Bu", "tests/t3/run.py"]

FROM suite AS cli
ADD runtime.tgz /opt/runtime/
CMD ["nice", "-n", "10", "python3", "-Bu", "-m", "tests.hosted_check"]
