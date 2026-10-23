<?php

namespace Tests\Unit\Services;

use App\Services\SystemHealthService;
use Illuminate\Config\Repository;
use Illuminate\Foundation\Application;
use Illuminate\Process\Exceptions\ProcessTimedOutException;
use Illuminate\Process\Factory;
use Illuminate\Support\Facades\Facade;
use Illuminate\Support\Facades\Process;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use ReflectionClass;
use Symfony\Component\Process\Exception\ProcessTimedOutException as SymfonyTimeout;
use Symfony\Component\Process\Process as SymfonyProcess;

require_once dirname(__DIR__, 3).'/app/Services/SystemHealthService.php';

class SystemHealthInodeTest extends TestCase
{
    private Application $app;

    protected function setUp(): void
    {
        $root = dirname(__DIR__, 3);
        $this->assertSame(realpath($root.'/app/Services/SystemHealthService.php'), (new ReflectionClass(SystemHealthService::class))->getFileName());
        $this->app = new Application($root);
        $this->app->useStoragePath(sys_get_temp_dir());
        $this->app->instance('config', new Repository(['health_thresholds' => require $root.'/config/health_thresholds.php']));
        $this->app->singleton(Factory::class);
        Facade::clearResolvedInstances();
        Facade::setFacadeApplication($this->app);
        Process::preventStrayProcesses();
    }

    protected function tearDown(): void
    {
        Facade::clearResolvedInstances();
        Facade::setFacadeApplication(null);
        Application::setInstance(null);
    }

    private function service(string $platform = 'Linux'): SystemHealthService
    {
        return new class($platform) extends SystemHealthService
        {
            public function __construct(private string $platform) {}

            protected function diskPlatform(): string
            {
                return $this->platform;
            }
        };
    }

    #[DataProvider('measuredCounts')]
    public function test_reports_counts_and_pressure_without_hiding_byte_pressure(string $counts, string $status, int $score, int $available): void
    {
        Process::fake(['*' => Process::result(" Inodes IUsed IFree\n $counts\n")]);
        $baseline = $this->service('Windows')->checkDiskSpace();
        $actual = $this->service()->checkDiskSpace();
        $this->assertSame($status, $actual['inodes']['status']);
        $this->assertSame($available, $actual['inodes']['available']);
        $this->assertSame(min($baseline['score'], $score), $actual['score']);
        $this->assertSame($baseline['healthy'] && $status === 'ok', $actual['healthy']);
        $this->assertSame($baseline['free_gb'], $actual['free_gb']);
        Process::assertRan(fn ($p) => $p->command === ['df', '--output=itotal,iused,iavail', '--', sys_get_temp_dir()]
            && $p->timeout === 2 && $p->environment['LC_ALL'] === 'C');
    }

    public static function measuredCounts(): array
    {
        return [
            'normal' => ['1000 200 800', 'ok', 100, 800],
            'warning boundary' => ['1000 900 100', 'warning', 80, 100],
            'critical boundary' => ['1000 950 50', 'critical', 20, 50],
            'exhausted' => ['1000 1000 0', 'critical', 20, 0],
            'display rounding cannot trigger pressure' => ['1000000 899999 100001', 'ok', 100, 100001],
        ];
    }

    #[DataProvider('invalidOutputs')]
    public function test_malformed_probe_is_unknown_not_healthy(string $output): void
    {
        Process::fake(['*' => Process::result($output)]);
        $actual = $this->service()->checkDiskSpace();
        $this->assertSame('unknown', $actual['status']);
        $this->assertSame('invalid_output', $actual['inodes']['reason']);
        $this->assertNull($actual['inodes']['healthy']);
        $this->assertFalse($actual['healthy']);
    }

    public static function invalidOutputs(): array
    {
        return array_map(fn ($x) => [$x], [
            '', "Inodes IUsed IFree\n100 20 80\n100 20 80", "Other IUsed IFree\n100 20 80",
            "Inodes IUsed IFree\n100 20 -1", "Inodes IUsed IFree\n100 20 100",
            "Inodes IUsed IFree\n0 1 0", "Inodes IUsed IFree\n1e3 200 800",
            "Inodes IUsed IFree\n999999999999999999999999999 20 80", "Inodes IUsed IFree\n100 20",
        ]);
    }

    #[DataProvider('unsupportedCounts')]
    public function test_filesystem_without_inode_accounting_is_explicitly_unsupported(string $counts): void
    {
        Process::fake(['*' => Process::result("Inodes IUsed IFree\n$counts\n")]);
        $baseline = $this->service('Darwin')->checkDiskSpace();
        $actual = $this->service()->checkDiskSpace();
        $this->assertSame('unsupported', $actual['inodes']['status']);
        $this->assertSame('filesystem', $actual['inodes']['reason']);
        $this->assertNull($actual['inodes']['available']);
        $this->assertSame($baseline['score'], $actual['score']);
        $this->assertSame($baseline['healthy'], $actual['healthy']);
    }

    public static function unsupportedCounts(): array
    {
        return [['- - -'], ['0 0 0']];
    }

    public function test_other_platform_does_not_execute_a_probe(): void
    {
        Process::fake();
        $actual = $this->service('Windows')->checkDiskSpace();
        $this->assertSame('unsupported', $actual['inodes']['status']);
        $this->assertSame('platform', $actual['inodes']['reason']);
        Process::assertNothingRan();
    }

    public function test_probe_exit_failure_does_not_leak_stderr_or_claim_health(): void
    {
        Process::fake(['*' => Process::result(errorOutput: 'private path detail', exitCode: 1)]);
        $actual = $this->service()->checkDiskSpace();
        $this->assertSame('probe_failed', $actual['inodes']['reason']);
        $this->assertFalse($actual['healthy']);
        $this->assertStringNotContainsString('private path', json_encode($actual));
    }

    public function test_timeout_is_bounded_and_reported_as_unknown(): void
    {
        $process = new SymfonyProcess(['df']);
        Process::fake(function ($pending) use ($process) {
            $this->assertSame(2, $pending->timeout);
            throw new ProcessTimedOutException(new SymfonyTimeout($process, SymfonyTimeout::TYPE_GENERAL), Process::result());
        });
        $actual = $this->service()->checkDiskSpace();
        $this->assertSame('probe_timeout', $actual['inodes']['reason']);
        $this->assertFalse($actual['healthy']);
    }

    public function test_config_thresholds_and_timeout_are_used(): void
    {
        config(['health_thresholds.system.inodes' => ['timeout_seconds' => 1, 'warning_available_percent' => 30, 'critical_available_percent' => 20]]);
        Process::fake(['*' => Process::result("Inodes IUsed IFree\n100 80 20")]);
        $this->assertSame('critical', $this->service()->checkDiskSpace()['inodes']['status']);
        Process::assertRan(fn ($p) => $p->timeout === 1);
    }

    #[DataProvider('invalidPolicies')]
    public function test_invalid_policy_is_unknown_without_process_execution(string $key, mixed $value): void
    {
        config(['health_thresholds.system.inodes.'.$key => $value]);
        Process::fake();
        $this->assertSame('invalid_policy', $this->service()->checkDiskSpace()['inodes']['reason']);
        Process::assertNothingRan();
    }

    public static function invalidPolicies(): array
    {
        return [
            ['warning_available_percent', 1], ['warning_available_percent', NAN],
            ['warning_available_percent', INF], ['critical_available_percent', 0],
            ['timeout_seconds', 0], ['timeout_seconds', '2'],
        ];
    }
}
