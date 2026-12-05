import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "solution" / "lib"))
from nsit import redact  # noqa: E402

ALNUM = "abcdefghij" + "KLMNOPQRST" + "0123456789"
RANDOM = "q8Vt2LmZ" + "pR4wXy7N" + "kB3sHd6J" + "fG1cTe5U"
LETTERS = "".join(chr(97 + i * 7 % 26) for i in range(28))
HEX = "9f86d081" + "884c7d659a2feaa0c55ad015"
SHORT = "Vwd" + "xvf"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY"
BASE64 = "K29pw5Mr" + "cLUb0iopt" + "ptihtp"
BASE64_ROWS = ("prod connection string is /" + BASE64, "the token is +" + BASE64, "pw: " + BASE64 + "==")

# (name, text containing the secret, the secret value)
SECRETS = [
    ("anthropic", "key " + "sk-" + "ant-api03-" + ALNUM, "sk-" + "ant-api03-" + ALNUM),
    ("github", "gh" + "p_" + ALNUM + "abcdef", "gh" + "p_" + ALNUM + "abcdef"),
    ("npm", "np" + "m_" + ALNUM + "ab", "np" + "m_" + ALNUM + "ab"),
    ("aws_key_id", "id AK" + "IA" + "ABCDEFGHIJKLMNOP here", "AK" + "IA" + "ABCDEFGHIJKLMNOP"),
    ("slack", "xo" + "xb-1234567890-" + ALNUM, "xo" + "xb-1234567890-" + ALNUM),
    ("pem", "-----BEGIN " + "RSA PRIVATE KEY-----\n" + ALNUM + "\n-----END RSA PRIVATE KEY-----", ALNUM),
    ("url_creds", "postgres://admin:" + "pumpkin42" + "@db.local/app", "pumpkin42"),
    ("bearer", "Authorization: " + "Bear" + "er " + ALNUM, ALNUM),
    ("jwt", "ey" + "JhbGciOiJIUzI1NiJ9.ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0.abc", "JzdWIiOiIxMjM0NTY3ODkwIn0"),
    ("stripe", "sk" + "_live_" + ALNUM, "sk" + "_live_" + ALNUM),
    ("google", "AI" + "za" + ALNUM + "12345", "AI" + "za" + ALNUM + "12345"),
    ("key_value", "DB_PASSWORD=" + "hunter2hunter2", "hunter2hunter2"),
    ("prose_password", "the db password is " + "pumpkin42", "pumpkin42"),
    ("prose_token", "remember the staging token is " + RANDOM[:12] + ", use it", RANDOM[:12]),
    ("entropy", "value " + RANDOM + " end", RANDOM),
    ("deploy_key_hex", "deploy key is " + HEX, HEX),
    ("cli_password_flag", "mysql --password " + "hunter2pass db", "hunter2pass"),
    ("quoted_with_spaces", 'password: "' + "correct horse battery" + '"', "horse"),
    ("aws_secret", "AWS secret access key is " + AWS_SECRET + " ok", AWS_SECRET),
    ("lowercase_hex", "Use this key for the staging deploy: stg_" + HEX + "abcdef12", HEX),
    ("bare_key_noun", "the key is " + "pumpkin42", "pumpkin42"),
    ("curl_user", "curl -u admin:" + "pumpkin42" + " https://x", "pumpkin42"),
    ("letters_password", "the QA box password is " + LETTERS + ", ask Dana", LETTERS),
    ("letters_passphrase", "passphrase: " + "correcthorse" + "batterystaple", "correcthorsebatterystaple"),
    ("auth_header", 'curl -H "Authorization: token ' + "pumpkin42" + '" x', "pumpkin42"),
    ("bare_pass", "db user app, pass " + LETTERS + ", host h", LETTERS),
    ("bare_pass_mixed", "db user app, pass " + "hunter2xk!" + " host h", "hunter2xk!"),
    ("user_slash_pass", "use the staging login admin / " + "Tr0ub4dor-x9", "Tr0ub4dor-x9"),
    ("user_colon_pass", "log in as user:" + "hunt3r2024x", "hunt3r2024x"),
    ("user_spaced_colon", "user root : " + "p4ssw0rdZ", "p4ssw0rdZ"),
    ("pass_suffix", "DEPLOY_PASS=" + "correcthorsebattery", "correcthorsebattery"),
    *((f"short_{i}", text.format(SHORT), SHORT) for i, text in enumerate((
        "password is {}", "token {}", "Staging pw is {}", "Wifi key: {}", "Shared login: admin / {}",
        "Use passphrase {} for the signing step", "login failed for user app with password {}.", "with {} as the password",
        "the password for prod db is {}", "sshpass -p {} ssh h", "redis-cli -a {} get x", "docker login -u bob -p {} r",
        "htpasswd -b f bob {}", "mysql -p{} db", "wget --http-password={} x", "lftp -u bob,{} h",
        "openssl enc -passin pass:{}", "zip -P {} a.zip f", "7z a -p{} a.7z", "keytool -storepass {} -k",
    ))),
    ("upper_hex", "id " + HEX.upper() + " end", HEX.upper()),
    ("gitlab", "gl" + "pat-" + ALNUM, "gl" + "pat-" + ALNUM),
    ("sendgrid", "SG." + ALNUM[:22] + "." + ALNUM, ALNUM[:22]),
    *((f"connector_{i}", text.format(LETTERS[:9]), LETTERS[:9]) for i, text in enumerate((
        "the DSN set to {}", "conn string -> {}", "webhook => {}", "use {} for the database url", "login: {}",
    ))),
    ("dashed_chain", "the db pw " + "maple-horse-" + "battery here", "maple-horse-battery"),
    ("capital_after_pw", "Hey, prod pw " + "Marigold" + "oy.", "Marigoldoy"),
    *((f"base64_{i}", text, BASE64) for i, text in enumerate(BASE64_ROWS)),
]

READABLE = [
    "id 123e4567-e89b-12d3-a456-426614174000 in code",
    "see src/components/UserProfileCard2.tsx and lib/api/v2/handlers/Invoice9.ts",
    "call getUserProfileByIdentifier2024 first",
    "author: Jane, max_tokens: 1000",
    "every commit has to pass the test suite",
    "the password is stored in vault, the token is rotated",
    "the auth service is deprecated, use sso",
    "Do not log the token to stdout",
    "Secret values never go into memory: only the variable name",
    "DEPLOY_TOKEN=<staging key> node deploy.js",
    "API_KEY=$STAGING_KEY and token: ${TOKEN}",
    "password=changeme, secret=***, api_key=xxxx, password: ...",
    "--token your-token-here",
    "the password is required",
    "the access code is mangoes",
    "the key is supplied via the DEPLOY_TOKEN env var",
    "the password is rotated weekly",
    "the admin panel is at admin/dashboard-v2",
    "account 1 / build2024a",
    "user:abc12345",
    "All tests must pass before merging",
    "that is why we pin numpy",
    "the build token expires daily",
    "we pin the node version",
    "pass the --verbose flag",
    "the session token expires after 1h",
    "tests must pass locally",
    "PIN entry screen",
    "login page redirects to /home",
    "we pin numpy==1.26 and always pass --no-cache",
    "password reset flow must use email links",
    "password hashing uses bcrypt",
    "api key rotation happens monthly",
    "passphrase length is at least 12",
    "deploy key lives in 1Password",
    "password policy requires symbols",
    "never log the password value",
    "store credentials in vault only",
    "rotate the api key monthly",
    "log the pw length, never the value",
    "the token expires after 1h",
    "set the log level to debug",
    "use pnpm for scripts",
    "the login is broken on Safari",
    "the key Bob gave us lives in vault",
    "config lives in /etc/app/config.yaml",
    "the token is stored in ~/.config/app/token",
]


class RedactTest(unittest.TestCase):
    def test_secrets_are_scrubbed(self):
        for name, text, value in SECRETS:
            with self.subTest(name):
                self.assertTrue(redact.contains_secret(text))
                out = redact.scrub(text)
                self.assertNotIn(value, out)
                self.assertFalse(redact.contains_secret(out))

    def test_readable_text_is_kept(self):
        for text in READABLE:
            with self.subTest(text):
                self.assertEqual(redact.scrub(text), text)
                self.assertFalse(redact.contains_secret(text))

    def test_credential_gate(self):
        for text in ("login is {}", "token set to {}", "creds => {}", "with {} as our pin", "the key for prod is {}"):
            with self.subTest(text):
                self.assertTrue(redact.looks_like_credential(text.format("Lantern" + "pk")))
        for text in ("the db webhook {}.", "prod DSN {} so you can test", "key " + "omyahewl", "login " + "ab12" + "cd34", *BASE64_ROWS):
            with self.subTest(text):
                self.assertTrue(redact.looks_like_credential(text.format("Harbor" + "dq")))
        for text in READABLE + ["the DSN lives in env DB_URL", "use 1Password for the creds"]:
            with self.subTest(text):
                self.assertFalse(redact.looks_like_credential(text))

    def test_env_file_and_environment_values(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, ".env").write_text("DB_HOST_ALT=valueFromEnv1\nNODE_ENV=production\nAPI_TOKEN=valueFromEnv5 # rotate\n")
            Path(root, ".env.local").write_text("export REGION_X='valueFromLocal2'\n")
            Path(root, ".env.example").write_text("SAMPLE=valueFromExample3\n")
            for folder, value in (("apps/web", "valueFromApp6"), ("node_modules/x", "valueFromDeps7")):
                Path(root, folder).mkdir(parents=True)
                Path(root, folder, ".env").write_text(f"APP_SECRET={value}\n")
            with mock.patch.dict(os.environ, {"NSIT_TEST_SECRET": "valueFromProcess4"}):
                text = "a valueFromEnv1 b valueFromLocal2 c valueFromExample3 d valueFromProcess4 production valueFromEnv5 valueFromApp6 valueFromDeps7"
                out = redact.scrub(text, root)
        self.assertEqual(
            out,
            "a [REDACTED:DB_HOST_ALT] b [REDACTED:REGION_X] c valueFromExample3 d [REDACTED:NSIT_TEST_SECRET]"
            " production [REDACTED:API_TOKEN] [REDACTED:APP_SECRET] valueFromDeps7",
        )


if __name__ == "__main__":
    unittest.main()
