"""Disposable MySQL 8.4 verification. Never connects to deployment databases.
Runs from repository root with backend/.venv/bin/python. Requires Docker.
Container and all database contents are removed even if tests fail.
"""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import pymysql

root=Path(__file__).resolve().parents[1]
name='nuts-v2-test-'+secrets.token_hex(6)
password=secrets.token_hex(24)
with tempfile.TemporaryDirectory(prefix='nuts-v2-mysql-') as temp:
    envfile=Path(temp)/'mysql.env'
    envfile.write_text(f'MYSQL_ROOT_PASSWORD={password}\nMYSQL_DATABASE=nuts_v2_test\n')
    envfile.chmod(0o600)
    try:
        subprocess.run(['docker','run','-d','--name',name,'--env-file',str(envfile),'-p','127.0.0.1::3306','--tmpfs','/var/lib/mysql','mysql:8.4'],check=True,capture_output=True)
        port=int(subprocess.check_output(['docker','inspect','--format','{{(index (index .NetworkSettings.Ports "3306/tcp") 0).HostPort}}',name],text=True).strip())
        print('Started disposable MySQL container',name,flush=True)
        for attempt in range(90):
            try:
                connection=pymysql.connect(host='127.0.0.1',port=port,user='root',password=password,database='nuts_v2_test')
                connection.close();break
            except pymysql.Error:
                if attempt==89:raise RuntimeError('Disposable MySQL did not become ready') from None
                time.sleep(1)
        url=f'mysql+pymysql://root:{password}@127.0.0.1:{port}/nuts_v2_test'
        env={**os.environ,'DATABASE_URL':url,'JWT_SECRET':'isolated-test-jwt-secret-at-least-32-characters','ADMIN_PASSWORD':'test-password-123456'}
        # Validate the REAL migration chain on MySQL before tests recreate tables.
        for args in [('upgrade','2c3d4e5f6071'),('upgrade','head'),('check',)]:
            result=subprocess.run([sys.executable,'-m','alembic',*args],cwd=root/'backend',env=env,capture_output=True,text=True)
            if result.returncode:
                print(result.stdout.replace(password,'[redacted]'));print(result.stderr.replace(password,'[redacted]'));sys.exit(result.returncode)
            print('Alembic '+' '.join(args)+' passed',flush=True)
            if args==('upgrade','2c3d4e5f6071'):
                connection=pymysql.connect(host='127.0.0.1',port=port,user='root',password=password,database='nuts_v2_test',autocommit=True)
                with connection.cursor() as cursor:
                    cursor.execute("INSERT INTO admins (id,username,password_hash,token_version,failed_attempts) VALUES (900,'v1-sentinel','hash',0,0)")
                    cursor.execute("INSERT INTO users (id,member_code,nickname,openid,created_at) VALUES (900,'V1SENTINEL','旧会员','old-openid','2026-10-01')")
                    cursor.execute("INSERT INTO point_logs (user_id,month_key,points_change,source_type,remark,operator_id,created_at) VALUES (900,'2026-10',12,'manual_adjust','旧积分',900,'2026-10-01')")
                    cursor.execute("INSERT INTO rewards (id,user_id,reward_type,reward_name,status,redeem_code,issued_at,stock_reserved,remark) VALUES (900,900,'REGULAR_50_OFF','旧奖励','pending','ABCDEF9876','2026-10-01',0,'旧流水')")
                    tables=['admins','users','point_logs','rewards']
                    before={}
                    for table in tables:
                        cursor.execute('SELECT * FROM '+table);before[table]=cursor.fetchall()
                connection.close()
            if args==('upgrade','head'):
                connection=pymysql.connect(host='127.0.0.1',port=port,user='root',password=password,database='nuts_v2_test')
                with connection.cursor() as cursor:
                    for table in tables:
                        cursor.execute('SELECT * FROM '+table)
                        assert cursor.fetchall()==before[table], 'V1 data changed during V2 upgrade: '+table
                connection.close()
                print('MySQL V1 member, identity, points and reward records preserved',flush=True)
        env['TEST_DATABASE_URL']=url
        result=subprocess.run([sys.executable,'-m','pytest','-q','--tb=short'],cwd=root/'backend',env=env)
        sys.exit(result.returncode)
    finally:
        subprocess.run(['docker','rm','-f',name],capture_output=True)
        print('Removed disposable test container',flush=True)
