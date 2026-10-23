# PLOS Public Export Manifest

Generated: 2026-10-12T23:51:12Z
Public base: 57ca4dd5181d013867e9243a9049df289abb9e22
Source: reviewed final v2.1 candidate tree; prepared public commits consolidated before publication
Source tree status: reviewed tracked worktree contents copied from the source tree
Tracked files copied: 3084

This export is a fresh public-candidate tree. It intentionally omits private
repository history, production operations docs, local Claude/MCP control files,
private credentials, generated dependency directories, personal archives,
operator-only stabilization checks, and private deployment paths.

The export helper remains in the public tree so maintainers can reproduce the
allowlist/audit workflow from their own internal source repositories.

First public GitHub push checklist:

```bash
sed -n '1,220p' docs/public-github-first-push-checklist.md
git commit -m "chore: seed public plos core"
scripts/guards/public-workflow-push-preflight.sh
git remote add origin <new-public-repo-url>
git push -u origin main
```

After pushing, confirm the GitHub Actions "Public Readiness" workflow passes,
including the "Docker Compose Config" job. Do not add a public remote to the
private source repository.

Suggested verification for maintainers preparing a public export:

```bash
scripts/public-smoke.sh --force "$HOME/tmp/personal-life-os-core-smoke"
```

For a shorter local check inside this exported tree, run:

```bash
PUBLIC_AUDIT_LIMIT=120 scripts/guards/public-release-audit.sh
scripts/guards/dependency-provenance-check.sh
git diff --check --cached
docker compose --env-file .env.example config --quiet
bash -n scripts/public-export.sh scripts/public-smoke.sh scripts/guards/dependency-provenance-check.sh scripts/guards/production-fix-commit-message-check.sh scripts/guards/public-github-monitor.sh scripts/guards/github-auth-storage-audit.sh scripts/guards/public-temp-artifact-cleanup.sh scripts/guards/public-workflow-push-preflight.sh
php artisan setup:doctor --profile=core --skip-services --json
php artisan setup:doctor --profile=media --skip-services --only=assets,browser,docker --json
python3 -B tests/Runtime/test_pdf_source_citations.py
DB_CONNECTION=sqlite DB_DATABASE=:memory: php artisan test tests/Unit/Logging/SensitiveLogContextProcessorTest.php tests/Unit/Services/RagSourceReferenceServiceTest.php tests/Unit/Services/AgentRoutingShadowServiceTest.php tests/Unit/Controllers/Api/ChatControllerRagSourceReferenceTest.php tests/Feature/Quality/RagSourceReferenceFrontendContractTest.php tests/Unit/Nodes/ResearchTopicRunnerPromptGuardrailTest.php tests/Unit/Nodes/ResearchQueryOutputControlTest.php tests/Unit/Controllers/Api/ResearchTopicRefinementContractTest.php tests/Unit/Services/ResearchOutcomePropagationTest.php tests/Unit/Services/UniversalResearchRuntimePolicyServiceTest.php tests/Unit/Setup tests/Unit/Commands/RagRetrievalEvidenceCommandTest.php tests/Unit/Commands/RagScaleReviewCommandTest.php tests/Unit/Nodes/PushoverNotifyTest.php tests/Unit/Services/GedZipExportTest.php tests/Unit/Services/MetadataWritebackSafetyTest.php tests/Feature/Console/AgentMemoryStatsCommandTest.php tests/Feature/Console/AwoReplayCommandTest.php tests/Feature/Console/SetupDoctorCommandTest.php tests/Feature/Console/GenealogyReviewPacketMaterializeCommandTest.php tests/Feature/Console/GenealogyTypedRemediationMaterializeCommandTest.php tests/Feature/Console/OpsMcpHealthCommandTest.php tests/Feature/Console/OpsReviewBacklogReportCommandTest.php tests/Feature/Quality/FixturesProvenanceTest.php tests/Feature/Quality/GitHubAuthStorageAuditGuardTest.php tests/Feature/Quality/KnowledgeFrontendContractTest.php tests/Feature/Quality/MediaLightboxFrontendContractTest.php tests/Feature/Quality/PublicExportPackagingTest.php tests/Feature/Quality/PublicGithubMonitorScriptTest.php tests/Feature/Quality/PublicMcpWorkspaceReadmeTest.php tests/Feature/Quality/PublicTempArtifactCleanupScriptTest.php tests/Feature/Quality/RepositoryGovernanceTest.php tests/Unit/Engine/MCPRouterHierarchicalRagToolTest.php tests/Unit/Services/RagChunkingProvenanceServiceTest.php tests/Unit/Services/PromptIntegrityPolicyTest.php tests/Unit/Services/UnifiedCliCompactionTest.php tests/Unit/Services/UnifiedCliFrameworkServicesTest.php tests/Unit/Services/UnifiedCliPromptCounterTest.php tests/Unit/Services/TaskCustodyExpiredOwnerSafetyTest.php tests/Unit/Services/TypeSafeJevDecisionServiceTest.php tests/Feature/Console/ColibriToolContractEvalCommandTest.php tests/Feature/Console/WorkflowPortableDefinitionCommandTest.php tests/Unit/Commands/JoplinTopicAndTranscriptCommandsTest.php tests/Unit/Commands/RagYouTubeSourceIdentityTest.php tests/Unit/Nodes/YouTube/YouTubeKeyPointsPostProcessorRuntimePolicyTest.php tests/Unit/Nodes/YouTube/YouTubeKeyPointsCompleteSourceTest.php tests/Unit/Nodes/YouTube/YouTubeKeyPointsOutputContractTest.php tests/Unit/Services/UnifiedCliWorkflowModelRoleTest.php tests/Unit/Nodes/YouTube/YouTubeKeyPointsScopeTest.php tests/Unit/Nodes/YouTube/YouTubeKeyPointsWorkflowPriorityTest.php tests/Unit/Nodes/YouTube/YouTubeNightlyPipelineTest.php tests/Unit/Services/JoplinYouTubeKnowledgeServiceTest.php tests/Unit/Services/RAGPublicationGuardTest.php tests/Unit/Services/RAGServiceTest.php tests/Unit/Services/SemDeDupServiceTest.php tests/Unit/Services/UnifiedCliRagIndexPostgresTest.php tests/Unit/Services/YouTubeMissingOriginalRetentionTest.php tests/Unit/Services/YouTubeTranscriptStorageServiceTest.php tests/Unit/Services/SystemHealthInodeTest.php tests/Unit/Services/McpExternalRuntimeAdmissionServiceTest.php tests/Unit/Http/Middleware/RequireMcpAuthorizationTest.php tests/Unit/Engine/MCPRouterRegistryPolicyGateTest.php
```

## Targeted follow-up candidate

The October23 follow-up is a scoped patch on existing public history, not a new
whole private export. It adds generic health/MCP/PDF source and synthetic tests;
optional runtime binaries, installed state and private operational evidence remain
excluded. [Candidate scope](docs/public-release/tldr-followups-20261023.md).
