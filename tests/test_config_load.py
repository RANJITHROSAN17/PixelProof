"""ProofConfig loading tests (no docker / network)."""

from proof.sandbox import ProofConfig


def test_defaults_when_no_file(tmp_path):
    cfg = ProofConfig.load(tmp_path)
    assert cfg.dev == ""
    assert cfg.routes == ["/"]


def test_loads_proof_toml(tmp_path):
    (tmp_path / "proof.toml").write_text(
        """
[proof]
install = "npm ci"
test = "npm test"
dev = "npm run dev"
port = 4000
routes = ["/", "/about"]
ready_timeout = 30
""",
        encoding="utf-8",
    )
    cfg = ProofConfig.load(tmp_path)
    assert cfg.install == "npm ci"
    assert cfg.port == 4000
    assert cfg.routes == ["/", "/about"]
    assert cfg.ready_timeout == 30


def test_node_project_guess(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    cfg = ProofConfig.load(tmp_path)
    assert "npm" in cfg.install
    assert cfg.port == 5173
