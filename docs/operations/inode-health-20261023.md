# Storage inode health

## Cause and behavior

`SystemHealthService::checkDiskSpace()` previously measured bytes only. A filesystem
can have free bytes but no available inodes, preventing new files. The same check
now includes an `inodes` object for the filesystem containing `storage_path()`.
It uses the existing Laravel Process facade with an argument array, `LC_ALL=C`,
and `df --output=itotal,iused,iavail -- <storage path>`. No shell interpolation,
filesystem walk, mount list, cleanup, package installation or database write occurs.
This implementation is original PLOS code using the installed system utility.

`config/health_thresholds.php` owns `system.inodes`: a two-second timeout,
warning at <=10% available, critical at <=5%. These are application configuration,
not observed host values. No new database registration or schema is required.
Invalid/missing configuration is reported as unknown; there is no hidden service
fallback. Comparisons use the unrounded ratio; the displayed percentage is rounded.

Successful results include total, used, available, available_percent, status,
healthy and score. Warning/critical pressure makes disk health false and lowers
its score to at most80/20. Existing byte pressure can always lower the score
further. Existing byte fields remain available. A failed/missing `df`, timeout,
or malformed output reports unknown, null inode counts/health, disk health false
and a score of at most80. Probe stderr is not exposed. Operators should inspect
`inodes.status/reason`, not interpret null counts as zero or successful measurement.

Non-Linux platforms and filesystems returning all-zero or unavailable (`-`)
inode counters report unsupported with null inode health/counts/score; byte
health remains unchanged. Linux utilities lacking GNU's output option report
unknown/probe_failed. No unsupported result claims measured inode health.

## Verification

Run `vendor/bin/phpunit tests/Unit/Services/SystemHealthInodeTest.php`.
The minimal application container loads the real configuration, source-pins the
service via reflection, fakes Process only, and opens no database. Synthetic cases
cover exhaustion, boundaries, rounding, configuration, malformed/overflow counts,
nonzero exit, timeout, unsupported filesystem/platform, and preservation of byte
fields/score. No live-host paths or data are test fixtures.

## Deployment and rollback

Deploy the service and configuration through the normal application release process. Clear/rebuild configuration through
that existing deployment process if cached. Read back the existing system-health
surface and verify the additive inode fields; the check observes the application's
storage filesystem only and says nothing about other mounts. Source verification is not acceptance of a particular installation.

Rollback reverts the service/config change through the same release process and
returns to byte-only reporting. No data migration, cleanup or metadata reversal
is needed. Existing health snapshots may retain their additive inode observation.
