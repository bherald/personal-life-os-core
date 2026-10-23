<?php

namespace Tests\Unit\Engine;

use App\Engine\MCPRouter;
use Exception;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;
use Tests\Support\PreservesSchemaTables;
use Tests\TestCase;

class MCPRouterRegistryPolicyGateTest extends TestCase
{
    use PreservesSchemaTables;

    protected function setUp(): void
    {
        parent::setUp();

        $this->preserveTables(['agent_tool_registry']);
        $this->createAgentToolRegistryTable();
    }

    protected function tearDown(): void
    {
        $this->restorePreservedTables();

        parent::tearDown();
    }

    public function test_registered_unavailable_mcp_tool_is_blocked_before_dispatch(): void
    {
        DB::table('agent_tool_registry')->insert([
            'name' => 'mcp_policy_gate_code_review',
            'mcp_server' => 'code-review',
            'mcp_tool' => '__policy_gate_missing_tool__',
            'enabled' => 1,
            'availability_status' => 'unavailable',
            'last_error' => 'Registry refresh marked the bridge unavailable.',
            'created_at' => now(),
            'updated_at' => now(),
        ]);

        $this->expectException(Exception::class);
        $this->expectExceptionMessage('unavailable by agent_tool_registry row mcp_policy_gate_code_review');

        app(MCPRouter::class)->callTool('code-review', '__policy_gate_missing_tool__', []);
    }

    public function test_registered_disabled_mcp_tool_is_blocked_before_dispatch(): void
    {
        DB::table('agent_tool_registry')->insert([
            'name' => 'mcp_policy_gate_disabled',
            'mcp_server' => 'code-review',
            'mcp_tool' => '__policy_gate_disabled_tool__',
            'enabled' => 0,
            'availability_status' => 'available',
            'created_at' => now(),
            'updated_at' => now(),
        ]);

        $this->expectException(Exception::class);
        $this->expectExceptionMessage('disabled by agent_tool_registry row mcp_policy_gate_disabled');

        app(MCPRouter::class)->callTool('code-review', '__policy_gate_disabled_tool__', []);
    }

    private function createAgentToolRegistryTable(): void
    {
        Schema::create('agent_tool_registry', function (Blueprint $table): void {
            $table->id();
            $table->string('name', 100)->unique();
            $table->string('mcp_server', 50)->nullable();
            $table->string('mcp_tool', 100)->nullable();
            $table->boolean('enabled')->default(true);
            $table->string('availability_status', 32)->default('unknown');
            $table->text('last_error')->nullable();
            $table->timestamps();
        });
    }
}
