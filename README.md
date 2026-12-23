# Fang-Atuin

An experimental, independent implementation of the Atuin sync server using the [Fang](https://github.com/hvckfy/Rattle-Fang) HTTP framework and Rattle.

The initial compatibility reference is upstream [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0). The goal is to preserve the unchanged upstream client protocol and existing database semantics, then measure comparable server workloads. The project is not yet a replacement for Atuin; it is not affiliated with upstream.

No production data, credentials or encryption keys should be supplied to experimental builds. Client-side encryption remains the responsibility of the upstream client.

Upstream Atuin is MIT-licensed. Retain its license and copyright notice wherever upstream material is adapted. See the implementation plan and verification notes as they become available.
