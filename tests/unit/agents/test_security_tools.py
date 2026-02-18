from agents.security_analyst.tools import run_static_checks


def test_detect_hardcoded_password():
    code = '''
password = "super_secret_123"
db_connection(password)
'''
    findings = run_static_checks(code, "python")
    assert len(findings) > 0
    assert any("password" in f["title"].lower() for f in findings)


def test_detect_eval():
    code = '''
user_input = input()
result = eval(user_input)
'''
    findings = run_static_checks(code, "python")
    assert any("eval" in f["title"].lower() for f in findings)


def test_detect_sql_injection():
    code = '''
query = f"SELECT * FROM users WHERE id = {user_id} DELETE FROM users"
'''
    findings = run_static_checks(code, "python")
    assert any("sql" in f["title"].lower() or "injection" in f["title"].lower() for f in findings)


def test_no_findings_clean_code():
    code = '''
def add(a: int, b: int) -> int:
    return a + b
'''
    findings = run_static_checks(code, "python")
    assert len(findings) == 0
