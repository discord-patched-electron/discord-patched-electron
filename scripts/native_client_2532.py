"""Reviewed Canary 1.0.2532 module revision 2 patch chain; see docs/agent/upstream-update-review.md#reviewed-client-snapshots."""

STAGES = {
    "hrd": (
        "59b52968ddf893cad64c544d62762cb3f183f5db58b8c5f40348fb8b30e55606",
        "536a423e586df04070f030d536dc1987a3c5cce0761f209a898dbfd7cc3f4d23",
        (
            (
                0x143EA00,
                bytes.fromhex("8bbd8c0300008d347fc1ee02"),
                bytes.fromhex("8bb58c0300008d3c76c1ef02"),
            ),
            (
                0x14419D0,
                bytes.fromhex("8bbdec0300008d347fc1ee02"),
                bytes.fromhex("8bb5ec0300008d3c76c1ef02"),
            ),
        ),
    ),
    "dimensions": (
        "536a423e586df04070f030d536dc1987a3c5cce0761f209a898dbfd7cc3f4d23",
        "aa3ffae973f71aa5f0483ff553625613c3e890d4b7ce2a35fe7945f9ef86f202",
        (
            (
                0xE482AE,
                bytes.fromhex("83c02083e0c083c12083e1c0"),
                bytes.fromhex("83c00183e0fe83c10183e1fe"),
            ),
        ),
    ),
    "decoder": (
        "aa3ffae973f71aa5f0483ff553625613c3e890d4b7ce2a35fe7945f9ef86f202",
        "7064bebe133361751425449606c98a19393d95c944a4a3da1e3ef036d78080a1",
        (
            (0x43F952, bytes.fromhex("7850"), bytes.fromhex("7842")),
            (
                0x43F979,
                bytes.fromhex(
                    "89c5e830f1f1ff84c00f85ca000000488d3daaaa3801488d350e7b3901488d0d657d3901ba7b120000eb2989c5e805f1f1ff84c00f859f000000488d3d7faa3801488d35e37a3901488d0d567d3901bab31200004189e831c0e8f9872400eb79"
                ),
                bytes.fromhex(
                    "89c5e830f1f1ff84c00f85ca000000488d0d737d3901ba7b120000eb2983f8f57509448d780ce9bc00000089c5e805f1f1ff84c00f859f000000488d0d647d3901bab3120000488d3d73aa3801488d35d77a39014189e831c0e8f9872400eb79"
                ),
            ),
        ),
    ),
    "chroma": (
        "7064bebe133361751425449606c98a19393d95c944a4a3da1e3ef036d78080a1",
        "e8a13a7fa862403b81cc96e2aa61437997dda9c412654dbfc6b8816a23d51cea",
        ((0x18DF3D8, bytes.fromhex(""), bytes.fromhex("")),),
    ),
    "clock": (
        "e8a13a7fa862403b81cc96e2aa61437997dda9c412654dbfc6b8816a23d51cea",
        "a0ef85e8a6c58bc4bbed2a19bab1cb81d11568c1c6a57e24d4e9d138d1da2ea7",
        ((0x440200, bytes.fromhex("418b46104889442428"), bytes.fromhex("498b46204889442428")),),
    ),
    "pacing": (
        "a0ef85e8a6c58bc4bbed2a19bab1cb81d11568c1c6a57e24d4e9d138d1da2ea7",
        "59016de35362e32057ddf06260137bf4ce1429d5ef7a06e25848496585ec357d",
        (
            (
                0x1832234,
                bytes.fromhex("312e302c323837352c38302c34302c2d36302c3300"),
                bytes.fromhex("322e352c303035302c38302c34302c2d36302c3300"),
            ),
        ),
    ),
    "pulse-reconnect": (
        "59016de35362e32057ddf06260137bf4ce1429d5ef7a06e25848496585ec357d",
        "3a173df843dd9219c832b6c0f44cf43ef8d5b1c0a15ff21d1afdedbfe555ead4",
        (
            (
                0x457FC0,
                bytes.fromhex(
                    "534883bf700200000074025bc34889fbe85bdeefff84c07521488d3d5d243701488d35fa2e3801488d0da6333801ba610f000031c0e8d6012300e8c17fe1ff488983700200004889c7e8e266e1ff488d35a23338014889c7e8d360e1ff48898378020000488d3505f6ffff4889c74889dae8ea67e1ff488bbb78020000488d35fce8ffff4889dae8a467e1ff488bbb7802000031f6ba0100000031c9e8ef8be1ff488bbb70020000488d3558333801e8bc74e1ff488bbb700200005be9cf81e1ff"
                ),
                bytes.fromhex(
                    "53488d9f70020000488b3b4885ff751fe8eb7fe1ff4889034889c7488d35e5333801e84975e1ff488b3be86182e1ff488b3be8296be1ff488b7b084885ff741ee8cb8ae1ff3c05726e488dbb90fdffffe86b010000488b7b08e8b28ee1ff488b3be8ca66e1ff488d358a3338014889c7e8bb60e1ff48894308488d35f0f5ffff4889c7488d9390fdffffe8d167e1ff488b7b08488d35e6e8ffff488d9390fdffffe88a67e1ff488b7b0831f631d2ffc231c9e8d98be1ff488b3be8b161e1ff5bc3"
                ),
            ),
            (
                0x1AB8D79,
                bytes.fromhex("410e1083024b0e08410e1002af0e08"),
                bytes.fromhex("410e10830202bf0e08c30000000000"),
            ),
        ),
    ),
}
# Canary 1.0.2541 retains the reviewed allocated sections except the ELF build ID.
STAGES_2541 = {
    "hrd": (
        "b88f4786a9011d259ac78d11dbd3aa9b8eb14d46643f6ef3f5ad86b7155d897f",
        "4030c0dbee5f086181eac4fc3437a964e016c1dfe5233a431edd271c153f93c1",
        STAGES["hrd"][2],
    ),
    "dimensions": (
        "4030c0dbee5f086181eac4fc3437a964e016c1dfe5233a431edd271c153f93c1",
        "5099bc1646806cfe8b9fe24cb38e3aafa6db8f8b2371aa0044c631089ecb1ee4",
        STAGES["dimensions"][2],
    ),
    "decoder": (
        "5099bc1646806cfe8b9fe24cb38e3aafa6db8f8b2371aa0044c631089ecb1ee4",
        "9b09ea27faf6f5f34e2de6be3dcd5ad2d0065a3479e5ea7accc8076422325889",
        STAGES["decoder"][2],
    ),
    "chroma": (
        "9b09ea27faf6f5f34e2de6be3dcd5ad2d0065a3479e5ea7accc8076422325889",
        "95f7d04457ad458cd416e2493c02cc3ca1f4fb32e5480f494f61b60528648967",
        STAGES["chroma"][2],
    ),
    "clock": (
        "95f7d04457ad458cd416e2493c02cc3ca1f4fb32e5480f494f61b60528648967",
        "2b0ddce549eff004480b06fb59f36c57f53ff8266d6cfc9ab46091a51423a906",
        STAGES["clock"][2],
    ),
    "pacing": (
        "2b0ddce549eff004480b06fb59f36c57f53ff8266d6cfc9ab46091a51423a906",
        "80047646d10e0720093150b4803c768f25a79d0eba3c1f079e1ae65fcf2a9d3e",
        STAGES["pacing"][2],
    ),
    "pulse-reconnect": (
        "80047646d10e0720093150b4803c768f25a79d0eba3c1f079e1ae65fcf2a9d3e",
        "af60afb19468d8dd270e0a821ed9bb902326a851cc2a3301ac72d4e4aab9bf14",
        STAGES["pulse-reconnect"][2],
    ),
}
REVISIONS = (STAGES, STAGES_2541)
HASHES = {
    digest
    for revision in REVISIONS
    for before, after, _ in revision.values()
    for digest in (before, after)
}


def reviewed(stage, digest):
    for revision in REVISIONS:
        before, after, sites = revision[stage]
        if digest in (before, after):
            return before, after, sites
        later = False
        for name, (_, output, _) in revision.items():
            later = later or name == stage
            if later and digest == output:
                return digest, digest, sites
    return None
