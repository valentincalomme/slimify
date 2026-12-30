# Get started

## Install slimify

<!-- --8<-- [start:install] -->
The first release is still being tried out. Until it is final, you need the option in these commands, because without it you get an older, empty package.

=== "uv"

    ```bash
    uv tool install --prerelease allow slimify
    ```

=== "pip"

    ```bash
    pip install --pre slimify
    ```
<!-- --8<-- [end:install] -->

You need Python 3.11 or later. Slimify has no dependencies.

!!! note "Commands that run your package"

    `slimify verify` and `slimify diagnose` import your package, so they need its dependencies. Install slimify in the same environment as your package to use them.

Check that it works:

```bash
slimify --version
```

## Follow a tutorial

<div class="grid cards" markdown>

- :lucide-package-open:{ .lg .middle } **Your first small wheel**

    ---

    Build a small package, look inside its wheel, and make it smaller. It takes about ten minutes.

    [Start the tutorial](first-wheel.md)

- :lucide-rocket:{ .lg .middle } **Slim every release**

    ---

    Let GitHub Actions slim, check and publish your wheels.

    [Start the tutorial](every-release.md)

</div>

Do you already know what you want to do? The [guides](../guides/index.md) go straight to the point.
