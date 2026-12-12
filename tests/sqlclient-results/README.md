# PowerShell SqlClient result handling

Run from MSYS2 with both source feeds installed.

```bash
bash tests/sqlclient-results/check.sh
bash tests/sqlclient-results/check.sh /e/psbuild.Aq0HCsu5/pw26/check-archives
```

The optional argument is an extraction root containing clang64 and ucrt64.
The scripts verify the loaded System.Data.SqlClient implementation against
the source archive and each PowerShell build's recorded archive hash.

The C# test starts its own loopback listener on an ephemeral port. It returns
two result sets for each of two batches on one connection. The first includes
a UTF-16 surrogate pair split across TDS packets followed by SQL NULL. The
second has an integer column. Both SqlDataAdapter.Fill and a sequential async
reader must preserve the data, schema and result boundaries. The peer checks
the incoming Unicode batch and returns fixed rows without evaluating SQL.

On 2026-12-12 all eight runs passed across installed PowerShell 7.4.20-25
and extracted 7.4.20-26, CLANG64 and UCRT64, STA and MTA. Both hosts in each
environment selected the same SqlClient 4.9.1-5 implementation.

| Environment | DLL SHA-256 |
| --- | --- |
| CLANG64 | 78ce4f7a83af026caa23bbce974c522d9a52e5d47760ffff44bc6669607ef42e |
| UCRT64 | 87955c1acea2b8ea3e668da90f6107b71936b092eebe871d59a6a4e259e0e6f2 |

Real SQL Server and LocalDB checks are tracked in [sqlclient-realdb](../sqlclient-realdb/README.md).

The [release 27 run](../sqlclient-mars-cancel/results-20261212.json) adds
a separate pooled case. After the first two batches, the client closes
its logical connection and opens a second with the same settings. The
peer accepts one physical socket and one login. It requires the reset bit
on the third batch alone, acknowledges the reset and returns the same
two result sets. The client also checks the physical connection identifier
and clears only this test's pool. All four installed PowerShell runs passed.
This covers the reset request and client reuse. A real server is still
needed to check the resulting database state.
