# Third-party notices

OSmosis is licensed under AGPL-3.0-only (see [LICENSE](LICENSE)). The parts
below come from, or follow, other projects and keep their own terms.

## Linux kernel patches

The files in `patches/` modify the Linux kernel and are licensed under
GPL-2.0-only, like the kernel itself. They are not part of the OSmosis program.

## Xiaomi account, unlock and sideload code

`web/mi_auth.py` and `tools/xiaomi_unlock.py` follow the login and unlock logic
of [migate](https://github.com/MiForge/migate) (MIT) and
[miunlock](https://github.com/MiForge/MiUnlockTool) (Apache-2.0).
`tools/xiaomi_sideload.py` and `tools/miassistant_flash.py` reimplement the
behaviour of [MiAssistantTool](https://github.com/MiForge/MiAssistantTool)
(Apache-2.0). The Apache License 2.0 is at
<https://www.apache.org/licenses/LICENSE-2.0>.

migate license:

```
MIT License

Copyright (c) 2026 offici5l

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
