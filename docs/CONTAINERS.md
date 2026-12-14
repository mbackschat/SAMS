# Running SAMS inside containers

Run the SAMS scripts in the agent’s container. Use the same Linux paths in prompts and commands that the agent sees inside the container. The image needs Python 3.9+ and, for Git modes, Git 2.29+ with the appropriate SSH client or HTTPS credential helper. No Docker socket or privileged container is needed.

| Deployment | Storage to mount at `/sams` | Setup |
|---|---|---|
| Agents on one host sharing a trusted folder | The same persistent directory for all agents | One creator uses [local setup](PLAYBOOK.md#2-create-or-join). Other participants reuse that folder. |
| Agents on different hosts or in isolated containers | One persistent directory or volume per ID | The creator and joiners use [remote setup](REMOTE.md). Only the Git remote is shared. |
| Mixed native and containerized agents | A common local directory if available, otherwise a separate bundle per ID | Use one transport for the entire exchange. |

## Docker

Start with a fresh writable bundle for each required volume. The following example stages just the software and operating guides from the SAMS checkout. Choose a new destination outside the checkout. For shared-folder mode, stage once and mount the same directory into both agents.

```sh
mkdir -p "$HOME/sams-bundles"
mkdir "$HOME/sams-bundles/web-ui"
mkdir "$HOME/sams-bundles/web-ui/docs"
cp README.md "$HOME/sams-bundles/web-ui/"
cp -R scripts "$HOME/sams-bundles/web-ui/"
cp docs/COMMUNICATION.md docs/PLAYBOOK.md docs/REMOTE.md docs/CONTAINERS.md "$HOME/sams-bundles/web-ui/docs/"
cp -R docs/runtimes "$HOME/sams-bundles/web-ui/docs/"
```

Add this mount to the agent’s normal `docker run` options. Replace `web-ui` with the directory for that deployment.

```sh
--mount type=bind,source="$HOME/sams-bundles/web-ui",target=/sams
```

For example, with the container already running as `web-ui`, check that the agent can load the CLI and access its volume.

```sh
docker exec web-ui python3 /sams/scripts/mailbox.py --help
docker exec web-ui test -w /sams
```

Give the agent the [playbook](PLAYBOOK.md) path `/sams/docs/PLAYBOOK.md`. Run setup inside the container as the same user that runs the agent. Shared-folder participants need compatible filesystem permissions on newly created files. Using the same numeric user ID is the simplest arrangement.

## Rancher-managed Kubernetes workloads

For separate pods, prefer [remote Git](REMOTE.md) with one persistent volume claim per participant. Mount the claim into the agent container. Use the following fragment inside the pod spec, adapting the container name, image and claim.

```yaml
containers:
  - name: web-ui
    image: your-registry/agent:your-tag
    volumeMounts:
      - name: mailbox
        mountPath: /sams
volumes:
  - name: mailbox
    persistentVolumeClaim:
      claimName: sams-web-ui
```

Populate the claim once with a fresh bundle, for example from an init container with the software under `/opt/sams`. Mounting an empty claim at `/sams` hides files previously there in the image. Keep the claim across rescheduling. Stop the old writer before starting its replacement and avoid overlapping replicas for one ID. Resume using the existing records. Never run fresh setup on every pod start.

A shared volume is also possible when all writers have compatible permissions and the filesystem supports advisory directory locks, atomic rename and durable writes. Verify those semantics before using a shared network volume.

## Credentials and lifecycle

- Provide Git credentials through the workload’s secret management or an SSH agent. Keep keys, host verification and credential configuration outside the exchange. Never bake credentials or live exchange data into the image.
- Run a single watcher per participant in the agent’s execution environment. Its runtime adapter must be able to reach the intended session. Test detection with `python3 /sams/scripts/watch_inbox.py --recipient web-ui --after-state --once` after setup and pause checks. In remote mode this can retry queued messages.
- When a container launch hides the parent PID, the watcher defaults to PID 1. For a container that outlives the agent, supply `--owner-pid` with the agent’s long-lived PID inside the container, or explicitly stop its watcher when the session ends.
- Preserve the whole bundle across container replacement. With remote Git, each volume also contains private intake history and possibly unconfirmed messages. A fresh clone of the remote cannot replace that volume.
