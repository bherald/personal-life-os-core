<?php

namespace Tests\Unit\Http\Middleware;

use App\Http\Controllers\Api\MCPController;
use App\Http\Middleware\RequireMcpAuthorization;
use App\Models\User;
use Illuminate\Cookie\CookieValuePrefix;
use Illuminate\Http\Request;
use Illuminate\Session\ArraySessionHandler;
use Illuminate\Session\Store;
use Illuminate\Support\Facades\DB;
use Laravel\Passport\AccessToken;
use Mockery;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

class RequireMcpAuthorizationTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $key = openssl_pkey_new(['private_key_bits' => 2048, 'private_key_type' => OPENSSL_KEYTYPE_RSA]);
        config(['passport.public_key' => openssl_pkey_get_details($key)['key']]);
        DB::shouldReceive('select', 'selectOne', 'table', 'insert', 'connection')->never();
        $this->app->instance(MCPController::class, Mockery::mock(MCPController::class));
    }

    public static function routes(): array
    {
        return [
            ['POST', '/api/mcp/call', 'call', 'mcp.tools.invoke'],
            ['POST', '/api/mcp/call-direct', 'callDirect', 'mcp.tools.invoke'],
            ['POST', '/api/mcp/call-direct-scoped', 'callDirectScoped', 'mcp.tools.invoke'],
            ['PUT', '/api/mcp/servers/fixture', 'updateServer', 'mcp.servers.manage'],
            ['POST', '/api/mcp/clear-cache', 'clearCache', 'mcp.servers.manage'],
            ['POST', '/api/mcp/servers/fixture/test/fixed', 'testTool', 'mcp.tools.invoke'],
        ];
    }

    #[DataProvider('routes')]
    public function test_actual_mutation_routes_refuse_anonymous_before_controller(string $method, string $uri, string $action, string $scope): void
    {
        $controller = app(MCPController::class);
        $controller->shouldNotReceive($action);
        $route = app('router')->getRoutes()->match(Request::create($uri, $method));
        $this->assertContains(RequireMcpAuthorization::class.':'.$scope, $route->gatherMiddleware());
        $this->json($method, $uri, ['server' => 'fixture', 'tool' => 'not-executed'])->assertUnauthorized();
    }

    public function test_invalid_bearer_is_rejected_by_existing_passport_guard_without_dispatch(): void
    {
        app(MCPController::class)->shouldNotReceive('callDirectScoped');
        $this->withHeader('Authorization', 'Bearer invalid-not-a-jwt')->postJson('/api/mcp/call-direct-scoped', [])->assertUnauthorized();
    }

    public function test_exact_token_scope_calls_existing_controller_once_without_session(): void
    {
        $user = $this->tokenUser(['mcp.tools.invoke']);
        $this->actingAs($user, 'api')->withHeader('Authorization', 'Bearer isolated-fixture');
        app(MCPController::class)->shouldReceive('callDirectScoped')->once()->andReturn(response()->json(['bounded' => true]));
        $this->postJson('/api/mcp/call-direct-scoped', ['server' => 'fixture'])->assertOk()->assertExactJson(['bounded' => true]);
    }

    public function test_wrong_scope_and_wildcard_never_reach_controller(): void
    {
        app(MCPController::class)->shouldNotReceive('callDirectScoped');
        foreach ([[], ['dtc.jobs.submit'], ['mcp.servers.manage'], ['*'], ['*', 'mcp.tools.invoke']] as $scopes) {
            $this->actingAs($this->tokenUser($scopes), 'api')->withHeader('Authorization', 'Bearer isolated-fixture');
            $this->postJson('/api/mcp/call-direct-scoped', ['server' => 'fixture'])->assertForbidden();
        }
    }

    public function test_invoke_scope_cannot_manage_servers_but_exact_manage_scope_can(): void
    {
        $controller = app(MCPController::class);
        $controller->shouldReceive('clearCache')->once()->andReturn(response()->json(['bounded' => true]));
        $this->actingAs($this->tokenUser(['mcp.tools.invoke']), 'api')->withHeader('Authorization', 'Bearer isolated-fixture');
        $this->postJson('/api/mcp/clear-cache')->assertForbidden();
        $this->actingAs($this->tokenUser(['mcp.servers.manage']), 'api');
        $this->postJson('/api/mcp/clear-cache')->assertOk();
    }

    public function test_browser_session_requires_exact_csrf_header_before_existing_ui_mutation(): void
    {
        $user = (new User)->forceFill(['id' => 7]);
        $this->actingAs($user, 'web')->withSession(['_token' => 'session-csrf']);
        app(MCPController::class)->shouldReceive('callDirect')->once()->andReturn(response()->json(['bounded' => true]));
        $this->postJson('/api/mcp/call-direct', [])->assertStatus(419);
        $this->withHeader('X-CSRF-TOKEN', 'wrong')->postJson('/api/mcp/call-direct', [])->assertStatus(419);
        $this->withHeader('X-CSRF-TOKEN', 'session-csrf')->postJson('/api/mcp/call-direct', [])->assertOk();
    }

    public function test_existing_encrypted_xsrf_cookie_header_is_supported(): void
    {
        $request = Request::create('/api/mcp/call-direct', 'POST');
        $session = new Store('isolated', new ArraySessionHandler(120));
        $session->put('_token', 'original-csrf');
        $request->setLaravelSession($session);
        $user = (new User)->forceFill(['id' => 7]);
        $request->setUserResolver(fn ($guard) => $guard === 'web' ? $user : null);
        $encrypter = app('encrypter');
        $request->headers->set('X-XSRF-TOKEN', $encrypter->encrypt(CookieValuePrefix::create('XSRF-TOKEN', $encrypter->getKey()).'original-csrf', false));
        $response = app(RequireMcpAuthorization::class)->handle($request, fn () => response()->json(['bounded' => true]));
        $this->assertSame(200, $response->getStatusCode());
    }

    public function test_invalid_presented_service_credential_never_falls_back_to_browser_session(): void
    {
        $request = Request::create('/api/mcp/call-direct', 'POST');
        $request->headers->set('Authorization', 'Bearer invalid');
        $user = (new User)->forceFill(['id' => 7]);
        $request->setUserResolver(fn ($guard) => $guard === 'web' ? $user : null);
        $calls = 0;
        $response = app(RequireMcpAuthorization::class)->handle($request, function () use (&$calls) {
            $calls++;

            return response()->json([]);
        });
        $this->assertSame(401, $response->getStatusCode());
        $this->assertSame(0, $calls);
    }

    private function tokenUser(array $scopes): User
    {
        return (new User)->forceFill(['id' => 7])->withAccessToken(new AccessToken(['oauth_scopes' => $scopes]));
    }
}
