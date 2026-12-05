"""Reviewed Canary 1.0.2531 patch chain; see docs/agent/upstream-update-review.md#reviewed-client-snapshots."""

STAGES = {
    "hrd": (
        "ab14f5fa4da4145a5a35b74ee853b322420c1b2eac3304a6772368091602a3b4",
        "ae28d8c66286fe1d612bf1b41e12da626aed96c5a580b7e425c5bf1a6a99547a",
        (
            (
                0x143E700,
                bytes.fromhex("8bbd8c0300008d347fc1ee02"),
                bytes.fromhex("8bb58c0300008d3c76c1ef02"),
            ),
            (
                0x14416D0,
                bytes.fromhex("8bbdec0300008d347fc1ee02"),
                bytes.fromhex("8bb5ec0300008d3c76c1ef02"),
            ),
        ),
    ),
    "dimensions": (
        "ae28d8c66286fe1d612bf1b41e12da626aed96c5a580b7e425c5bf1a6a99547a",
        "7307025b64566afd9763d865a52c5069cd7eaaf880fc75a9a5db2d43d9a95399",
        (
            (
                0xE47FAE,
                bytes.fromhex("83c02083e0c083c12083e1c0"),
                bytes.fromhex("83c00183e0fe83c10183e1fe"),
            ),
        ),
    ),
    "decoder": (
        "7307025b64566afd9763d865a52c5069cd7eaaf880fc75a9a5db2d43d9a95399",
        "9f6d9a8c8515bcdbb3a1d348e2c8b9fed7e009eac00267b7d62d86827b282a78",
        (
            (0x43F672, bytes.fromhex("7850"), bytes.fromhex("7842")),
            (
                0x43F699,
                bytes.fromhex(
                    "89c5e810f4f1ff84c00f85ca000000488d3d8aad3801488d35ee7d3901488d0d45803901ba7b120000eb2989c5e8e5f3f1ff84c00f859f000000488d3d5fad3801488d35c37d3901488d0d36803901bab31200004189e831c0e8f9872400eb79"
                ),
                bytes.fromhex(
                    "89c5e810f4f1ff84c00f85ca000000488d0d53803901ba7b120000eb2983f8f57509448d780ce9bc00000089c5e8e5f3f1ff84c00f859f000000488d0d44803901bab3120000488d3d53ad3801488d35b77d39014189e831c0e8f9872400eb79"
                ),
            ),
        ),
    ),
    "chroma": (
        "9f6d9a8c8515bcdbb3a1d348e2c8b9fed7e009eac00267b7d62d86827b282a78",
        "ec7f8626c379c67718cb06ff0b1bde1b63207b82ea97921c4fc6e6df5ed2b8ca",
        ((0x18DF3D8, bytes.fromhex(""), bytes.fromhex("")),),
    ),
    "clock": (
        "ec7f8626c379c67718cb06ff0b1bde1b63207b82ea97921c4fc6e6df5ed2b8ca",
        "527e4e76abcb25a34d18f804d83f50f740f014c6c24781c7ae8bd53308a5affd",
        ((0x43FF20, bytes.fromhex("418b46104889442428"), bytes.fromhex("498b46204889442428")),),
    ),
    "pacing": (
        "527e4e76abcb25a34d18f804d83f50f740f014c6c24781c7ae8bd53308a5affd",
        "6923b6421f329235a4d5c7aeda65e2a5ac7411d15e1010e1e6226738993e1d86",
        (
            (
                0x1832234,
                bytes.fromhex("312e302c323837352c38302c34302c2d36302c3300"),
                bytes.fromhex("322e352c303035302c38302c34302c2d36302c3300"),
            ),
        ),
    ),
    "pulse-reconnect": (
        "6923b6421f329235a4d5c7aeda65e2a5ac7411d15e1010e1e6226738993e1d86",
        "552bd0b8a9bf837f8c96b0f084af9eba7861d1f6239a87d9e1f1f81e70705a64",
        (
            (
                0x457CE0,
                bytes.fromhex(
                    "534883bf700200000074025bc34889fbe83be1efff84c07521488d3d3d273701488d35da313801488d0d86363801ba610f000031c0e8d6012300e8a182e1ff488983700200004889c7e8c269e1ff488d35823638014889c7e8b363e1ff48898378020000488d3505f6ffff4889c74889dae8ca6ae1ff488bbb78020000488d35fce8ffff4889dae8846ae1ff488bbb7802000031f6ba0100000031c9e8cf8ee1ff488bbb70020000488d3538363801e89c77e1ff488bbb700200005be9af84e1ff"
                ),
                bytes.fromhex(
                    "53488d9f70020000488b3b4885ff751fe8cb82e1ff4889034889c7488d35c5363801e82978e1ff488b3be84185e1ff488b3be8096ee1ff488b7b084885ff741ee8ab8de1ff3c05726e488dbb90fdffffe86b010000488b7b08e89291e1ff488b3be8aa69e1ff488d356a3638014889c7e89b63e1ff48894308488d35f0f5ffff4889c7488d9390fdffffe8b16ae1ff488b7b08488d35e6e8ffff488d9390fdffffe86a6ae1ff488b7b0831f631d2ffc231c9e8b98ee1ff488b3be89164e1ff5bc3"
                ),
            ),
            (
                0x1AB8CC1,
                bytes.fromhex("410e1083024b0e08410e1002af0e08"),
                bytes.fromhex("410e10830202bf0e08c30000000000"),
            ),
        ),
    ),
}
HASHES = {digest for before, after, _ in STAGES.values() for digest in (before, after)}


def reviewed(stage, digest):
    before, after, sites = STAGES[stage]
    if digest in (before, after):
        return before, after, sites
    later = False
    for name, (_, output, _) in STAGES.items():
        later = later or name == stage
        if later and digest == output:
            return digest, digest, sites
    return None
