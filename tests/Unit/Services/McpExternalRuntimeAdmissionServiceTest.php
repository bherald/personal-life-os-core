<?php

namespace Tests\Unit\Services;

use App\Services\McpExternalRuntimeAdmissionService;
use Illuminate\Filesystem\Filesystem;
use Tests\TestCase;

class McpExternalRuntimeAdmissionServiceTest extends TestCase
{
    private string $projectRoot;

    protected function setUp(): void
    {
        parent::setUp();

        $this->projectRoot = sys_get_temp_dir().'/plos-mcp-admission-'.bin2hex(random_bytes(8));
        mkdir($this->projectRoot, 0777, true);
    }

    protected function tearDown(): void
    {
        (new Filesystem)->deleteDirectory($this->projectRoot);

        parent::tearDown();
    }

    public function test_rejects_indirect_and_module_launchers(): void
    {
        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);

        $this->assertSame('indirect_launcher', $service->inspect([
            'command' => 'npx',
            'args' => ['-y', '@example/server'],
        ])['reason_code']);
        $this->assertSame('module_launcher', $service->inspect([
            'command' => '/usr/bin/python3',
            'args' => ['-m', 'example_server'],
        ])['reason_code']);
    }

    public function test_admits_direct_runtime_by_content_identity(): void
    {
        $command = $this->writeFile('bin/example-server', "#!/bin/sh\nexit 0\n");

        $admission = (new McpExternalRuntimeAdmissionService($this->projectRoot))->inspect([
            'command' => $command,
            'args' => [],
        ]);

        $this->assertTrue($admission['admitted']);
        $this->assertSame('content_identity', $admission['pin_type']);
    }

    public function test_rejects_remote_transport_and_options_instead_of_silently_ignoring_them(): void
    {
        $command = $this->writeFile('bin/example-server', "#!/bin/sh\nexit 0\n");
        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);

        foreach (['http', 'streamable_http', 'sse'] as $transport) {
            $admission = $service->inspect([
                'transport' => $transport,
                'command' => $command,
            ]);

            $this->assertFalse($admission['admitted']);
            $this->assertSame('unsupported_transport', $admission['reason_code']);
        }

        foreach (['url', 'headers', 'request_init', 'requestInit'] as $option) {
            $admission = $service->inspect([
                'transport' => 'external_process',
                'command' => $command,
                $option => $option === 'url' ? 'https://mcp.example.test' : [],
            ]);

            $this->assertFalse($admission['admitted']);
            $this->assertSame('unsupported_transport_option', $admission['reason_code']);
        }
    }

    public function test_admits_explicit_stdio_transport(): void
    {
        $command = $this->writeFile('bin/example-server', "#!/bin/sh\nexit 0\n");

        $admission = (new McpExternalRuntimeAdmissionService($this->projectRoot))->inspect([
            'transport' => 'stdio',
            'command' => $command,
        ]);

        $this->assertTrue($admission['admitted']);
        $this->assertSame('content_identity', $admission['pin_type']);
    }

    public function test_rejects_non_executable_command_file(): void
    {
        $command = $this->writeFile('bin/example-server', "#!/bin/sh\nexit 0\n");
        chmod($command, 0644);

        $admission = (new McpExternalRuntimeAdmissionService($this->projectRoot))->inspect([
            'command' => $command,
            'args' => [],
        ]);

        $this->assertFalse($admission['admitted']);
        $this->assertSame('command_unresolved', $admission['reason_code']);
    }

    public function test_interpreter_requires_resolved_file_entrypoint(): void
    {
        $node = $this->writeFile('bin/node', "#!/bin/sh\nexit 0\n");
        $entrypoint = $this->writeFile('servers/example.cjs', "process.exit(0);\n");
        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);

        $this->assertSame('entrypoint_unresolved', $service->inspect([
            'command' => $node,
            'args' => [],
        ])['reason_code']);
        $this->assertTrue($service->inspect([
            'command' => $node,
            'args' => [$entrypoint],
        ])['admitted']);
    }

    public function test_content_identity_node_requires_the_first_argument_to_be_the_file_entrypoint(): void
    {
        $node = $this->writeFile('bin/node', "#!/bin/sh\nexit 0\n");
        $entrypoint = $this->writeFile('servers/example.cjs', "process.exit(0);\n");
        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);

        foreach ([
            ['--eval', 'process.exit(0)', $entrypoint],
            ['--eval=process.exit(0)', $entrypoint],
            ['-e', 'process.exit(0)', $entrypoint],
            ['--print', '1 + 1', $entrypoint],
            ['-p1+1', $entrypoint],
            ['--require', $entrypoint, '--eval', 'process.exit(0)'],
            ['missing-entrypoint.cjs', $entrypoint],
        ] as $args) {
            $admission = $service->inspect(['command' => $node, 'args' => $args]);
            $this->assertFalse($admission['admitted'], json_encode($args));
            $this->assertSame('entrypoint_unresolved', $admission['reason_code']);
        }
    }

    public function test_direct_node_file_keeps_script_arguments_including_flag_like_values(): void
    {
        $node = $this->writeFile('bin/node', "#!/bin/sh\nexit 0\n");
        $entrypoint = $this->writeFile('servers/example.cjs', "process.exit(0);\n");
        $config = ['command' => $node, 'args' => [$entrypoint, '--eval', '  Literal application argument  ']];
        $before = $config;
        $admission = (new McpExternalRuntimeAdmissionService($this->projectRoot))->inspect($config);

        $this->assertTrue($admission['admitted']);
        $this->assertSame('content_identity', $admission['pin_type']);
        $this->assertSame($before, $config);
    }

    public function test_npm_pin_requires_exact_manifest_lock_install_and_binary_ownership(): void
    {
        $package = '@example/server';
        $version = '1.2.3';
        $binary = $this->writeFile('node_modules/@example/server/dist/index.js', "#!/usr/bin/env node\n");
        $this->writeJson('package.json', ['dependencies' => [$package => $version]]);
        $this->writeJson('package-lock.json', [
            'packages' => [
                'node_modules/'.$package => [
                    'version' => $version,
                    'integrity' => 'sha512-'.base64_encode(hash('sha512', 'fixture', true)),
                ],
            ],
        ]);
        $this->writeJson('node_modules/@example/server/package.json', ['version' => $version]);

        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);
        $config = [
            'command' => $binary,
            'args' => [],
            'runtime_pin' => ['type' => 'npm_lock', 'package' => $package, 'version' => $version],
        ];

        $admission = $service->inspect($config);
        $this->assertTrue($admission['admitted']);
        $this->assertSame('npm_lock', $admission['pin_type']);

        $config['runtime_pin']['version'] = '1.2.4';
        $this->assertSame('manifest_pin_mismatch', $service->inspect($config)['reason_code']);

        $config['runtime_pin']['version'] = $version;
        $config['command'] = $this->writeFile('bin/unrelated-server', "#!/bin/sh\nexit 0\n");
        $this->assertSame('binary_package_mismatch', $service->inspect($config)['reason_code']);
    }

    public function test_explicit_node_launch_preserves_package_admission_and_rejects_flags_or_undeclared_scripts(): void
    {
        $package = '@example/server';
        $this->writeJson('package.json', ['dependencies' => [$package => '1.2.3']]);
        $this->writeJson('package-lock.json', ['packages' => ['node_modules/'.$package => [
            'version' => '1.2.3', 'integrity' => 'sha512-'.base64_encode('fixture'),
        ]]]);
        $this->writeJson('node_modules/'.$package.'/package.json', ['version' => '1.2.3', 'bin' => ['server' => 'index.js']]);
        $entrypoint = $this->writeFile('node_modules/'.$package.'/index.js', 'process.exit(0);');
        $node = $this->writeFile('bin/node', "#!/bin/sh\nexit 0\n");
        $config = ['command' => $node, 'args' => [$entrypoint, '  Original José  '],
            'runtime_pin' => ['type' => 'npm_lock', 'package' => $package, 'version' => '1.2.3']];
        $service = new McpExternalRuntimeAdmissionService($this->projectRoot);
        $this->assertSame('npm_lock', $service->inspect($config)['pin_type']);
        $config['args'] = ['--eval', 'dangerous()', $entrypoint];
        $this->assertSame('entrypoint_unresolved', $service->inspect($config)['reason_code']);
        $config['args'] = [$this->writeFile('node_modules/'.$package.'/other.js', 'process.exit(0);')];
        $this->assertSame('entrypoint_not_declared', $service->inspect($config)['reason_code']);
        $config['args'] = [$entrypoint];
        $this->writeJson('node_modules/'.$package.'/package.json', ['version' => '9.9.9', 'bin' => 'index.js']);
        $this->assertSame('installed_pin_mismatch', $service->inspect($config)['reason_code']);
        foreach (['powershell.exe', 'npx.cmd', 'npm.bat'] as $command) {
            $this->assertSame('indirect_launcher', $service->inspect(['command' => $command])['reason_code']);
        }
    }

    private function writeFile(string $relativePath, string $contents): string
    {
        $path = $this->projectRoot.'/'.$relativePath;
        $directory = dirname($path);
        if (! is_dir($directory)) {
            mkdir($directory, 0777, true);
        }
        file_put_contents($path, $contents);
        chmod($path, 0755);

        return $path;
    }

    /** @param array<string,mixed> $contents */
    private function writeJson(string $relativePath, array $contents): void
    {
        $this->writeFile(
            $relativePath,
            json_encode($contents, JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT)."\n",
        );
    }
}
