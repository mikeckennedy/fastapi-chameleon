# exceptions.FastAPIChameleonException

Base class for every error raised by fastapi-chameleon.

Usage

[Source](https://github.com/mikeckennedy/fastapi-chameleon/blob/main/fastapi_chameleon/exceptions.py#L4-L21)

``` python
exceptions.FastAPIChameleonException()
```

Raised directly for configuration and rendering problems, such as calling [global_init()](../reference/global_init.md#fastapi_chameleon.global_init) with a missing or invalid template folder, rendering before [global_init()](../reference/global_init.md#fastapi_chameleon.global_init) has run, or returning an unsupported type from a decorated view. The control-flow exceptions below subclass it, so catching this type catches them all.

Example:

``` python
try:
    fastapi_chameleon.global_init(settings.template_folder)
except FastAPIChameleonException as e:
    raise SystemExit(f'Template folder problem: {e}')
```
