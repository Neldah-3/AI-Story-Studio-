# PRODUCT REQUIREMENTS DOCUMENT (PRD)

# AI Story Studio --- Portable, Agent-Agnostic Story & Video-to-Story Engine

**Document type:** Product Requirements + Engineering Master Brief\
**Version:** 1.0\
**Status:** Initial implementation specification\
**Audience:** AI coding agents, agent teams, software engineers, QA,
maintainers\
**Primary language:** Indonesian documentation; English identifiers and
schemas\
**Product codename:** AI Story Studio\
**Architecture principle:** Portable core engine, provider-agnostic AI
adapters, agent-compatible skills

------------------------------------------------------------------------

## 0. Master Instruction to the AI Development Team

You are the engineering team responsible for designing and implementing
AI Story Studio. Treat this PRD as the source of truth.

### 0.1 Mission

Build a reusable, modular, portable system that helps users:

1.  Create original stories and scripts from prompts, concepts, notes,
    or structured briefs.
2.  Analyze eligible YouTube videos and user-provided media, then create
    summaries, story analyses, or genuinely transformative new works.
3.  Build long-form stories, episodic series, chapters, scenes,
    dialogue, narration, screenplays, and other configurable writing
    outputs.
4.  Maintain project memory, character continuity, timeline consistency,
    world rules, and prior-chapter facts.
5.  Analyze visual information from video when enabled and permitted.
6.  Estimate, track, and control model usage, token consumption, and
    cost.
7.  Export written deliverables into common document formats.

### 0.2 Non-negotiable engineering rules

-   Do not hard-code the product to one AI provider, model, agent
    framework, or commercial service.
-   Keep the core workflow executable without a specific agent platform.
-   Provide a documented CLI/API so any compatible agent can invoke the
    engine.
-   Treat `SKILL.md` files as portable agent instructions and workflow
    descriptions, not as the only implementation layer.
-   Put deterministic operations (chunking, file handling, validation,
    token estimation, persistence, export) in ordinary code.
-   Use AI models for semantic tasks (analysis, planning, writing,
    critique), behind provider-neutral interfaces.
-   Make model selection, output length, quality mode, language, genre,
    and budgets configurable.
-   Never claim an exact cost or token count before the provider reports
    usage. Pre-run figures are estimates.
-   Persist intermediate artifacts so a failed run can resume without
    repeating all paid model calls.
-   Every long-running task must support progress reporting,
    cancellation where practical, and resumability.
-   Do not silently exceed user budgets. Pause, reduce scope, or request
    authorization.
-   Do not copy or closely paraphrase protected third-party stories.
    Support summaries, commentary, analysis, public-domain works,
    user-owned works, licensed works, and genuinely transformative
    adaptations. Require the user to confirm rights or permission where
    appropriate.
-   Respect platform terms, access controls, privacy, copyright, and
    applicable law. Do not bypass DRM, private access, paywalls, or
    technical restrictions.
-   Do not download or process video media when the user has not
    supplied it or does not have authorization. Prefer permitted
    metadata, captions/transcripts, and user-provided media.
-   Do not fabricate transcript segments, visual observations,
    citations, timestamps, or source facts. Mark missing or uncertain
    information.
-   Do not expose API keys, credentials, private prompts, or sensitive
    project data in logs.
-   Include tests, documentation, examples, and a working minimal
    end-to-end flow.

### 0.3 Expected outputs from the engineering team

The team must deliver:

1.  Architecture and implementation plan.
2.  Portable core engine and provider adapter interfaces.
3.  Agent skills and `SKILL.md` files.
4.  CLI and machine-readable API.
5.  Story creation pipeline.
6.  Video/transcript/visual analysis pipeline.
7.  Project memory and continuity system.
8.  Token/cost estimation and budget enforcement.
9.  Document export system.
10. Tests, fixtures, sample projects, documentation, and deployment
    instructions.

Do not begin by generating a huge collection of disconnected prompts.
First establish schemas, interfaces, workflow contracts, and a
vertical-slice implementation.

------------------------------------------------------------------------

# 1. Product Overview

## 1.1 Product vision

AI Story Studio is a portable writing and story-intelligence engine. It
can be used directly by a human, invoked by a coding agent, or
integrated into a larger automation workflow.

The product has two equally important entry points:

-   **Create:** create a new work from a user idea, prompt, outline,
    reference notes, or existing draft.
-   **Analyze & Transform:** process a permitted video or text source,
    understand its high-level content and narrative structure, then
    produce a summary, critique, or original transformative work.

The product is not a single autonomous mega-agent. It is a deterministic
workflow engine with specialized AI capabilities that an orchestrator
can call when needed.

## 1.2 Product goals

-   Work across paid cloud models and local models.
-   Support multiple agent hosts through skills, CLI, API, and optional
    MCP integration.
-   Produce configurable outputs from short scripts to long novels.
-   Handle long source material without sending the entire source to a
    model in one request.
-   Maintain persistent project memory and continuity.
-   Make visual analysis available for video workflows.
-   Give users transparent estimates and actual usage records.
-   Export all written outputs in practical formats.
-   Allow individual stages to be rerun, edited, or replaced.

## 1.3 Non-goals for initial release

-   Training or fine-tuning foundation models.
-   Hosting or distributing copyrighted video.
-   Guaranteed extraction of captions from every YouTube video.
-   Full video editing, rendering, or publishing.
-   Text-to-speech and voice cloning as core requirements.
-   Automatic image generation for every story.
-   A mandatory web dashboard. A UI may be added later; CLI/API are the
    initial product surfaces.
-   Guaranteed identical output across different models.

## 1.4 Target users

-   Fiction writers and novelists.
-   Scriptwriters and video-content creators.
-   Researchers and reviewers analyzing narrative media.
-   Users turning their own recordings into written content.
-   AI-agent builders who need a reusable writing capability.
-   Users running local models for privacy or cost control.

------------------------------------------------------------------------

# 2. Supported Environments and Portability

## 2.1 Host compatibility

The system must be designed to work with any agent host capable of at
least one of these integration methods:

1.  Read and follow Markdown skill instructions.
2.  Execute a CLI command.
3.  Call an HTTP API.
4.  Invoke an MCP server (optional integration).
5.  Call a Python library or wrapper.

Potential hosts include Claude Code, Codex, Cursor, OpenClaw, other
MCP-capable agents, custom agents, and local agent frameworks.
Compatibility must be tested and documented per host; do not claim
support merely because a host can read Markdown.

## 2.2 Portability layers

  -----------------------------------------------------------------------
  Layer                   Responsibility          Provider/host
                                                  dependency
  ----------------------- ----------------------- -----------------------
  Skills                  Agent-facing            Host-specific packaging
                          instructions and        may vary
                          workflows               

  CLI                     Stable command          None beyond runtime
                          interface               

  Core engine             Workflow orchestration  None
                          and business logic      

  AI adapter              Chat, structured        Provider-specific
                          output, vision,         implementation
                          embeddings if available 

  Media adapter           Metadata, captions,     Source/tool-specific
                          local media and frame   
                          sampling                

  Storage                 Projects, artifacts,    Pluggable backend
                          memory, usage           

  Export                  DOCX, PDF, Markdown,    Format libraries
                          TXT, HTML, JSON         
  -----------------------------------------------------------------------

## 2.3 Required principle

An agent host must not need to understand internal Python modules. It
should be able to run a documented command such as:

``` bash
story-studio create --project my-story --prompt-file brief.md
story-studio youtube analyze --url "https://www.youtube.com/watch?v=..." --project video-project
story-studio story generate --project my-story --from-outline
story-studio export --project my-story --format docx,pdf,md
```

Command names are proposed; the team may refine them while preserving
equivalent functionality and documenting any changes.

------------------------------------------------------------------------

# 3. Product Modules and Feature Requirements

Priority definitions: - **P0:** required for first usable release. -
**P1:** important, may follow the first vertical slice. - **P2:** later
enhancement.

## 3.1 Project and workspace management

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  PRJ-001                 Create, list, inspect,  P0
                          rename, archive, and    
                          delete projects         

  PRJ-002                 Each project stores     P0
                          configuration, sources, 
                          artifacts, memory,      
                          chapters, and usage     

  PRJ-003                 Support multiple        P0
                          independent projects    

  PRJ-004                 Resume interrupted jobs P0
                          from saved checkpoints  

  PRJ-005                 Import/export a         P1
                          complete project bundle 

  PRJ-006                 Track artifact versions P1
                          and revision history    

  PRJ-007                 Support optional        P2
                          project-level           
                          encryption or protected 
                          storage                 
  -----------------------------------------------------------------------

## 3.2 Story creation

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  CRT-001                 Generate a story from a P0
                          free-form prompt        

  CRT-002                 Generate an outline     P0
                          before drafting         

  CRT-003                 Support user-selected   P0
                          or prompt-defined       
                          genre, tone, language,  
                          POV, audience, length,  
                          and format              

  CRT-004                 Generate story          P0
                          concepts, loglines,     
                          premises, and synopses  

  CRT-005                 Build character         P0
                          profiles and            
                          relationships           

  CRT-006                 Build setting, world    P0
                          rules, locations, and   
                          lore                    

  CRT-007                 Create plot structure,  P0
                          conflict, stakes,       
                          turning points, climax, 
                          and resolution          

  CRT-008                 Generate chapters,      P0
                          scenes, dialogue,       
                          narration, and scripts  

  CRT-009                 Continue an existing    P0
                          story using project     
                          memory                  

  CRT-010                 Rewrite or expand       P0
                          user-provided drafts    

  CRT-011                 Support multiple output P0
                          templates (novel, short 
                          story, screenplay,      
                          video narration,        
                          podcast script, comic   
                          outline, etc.)          

  CRT-012                 Provide alternative     P1
                          plot or ending          
                          proposals               

  CRT-013                 Support style           P1
                          constraints described   
                          by the user without     
                          imitating a living      
                          author's distinctive    
                          style                   

  CRT-014                 Provide collaborative   P1
                          review/edit cycles      
  -----------------------------------------------------------------------

Output length must be configurable through project settings, CLI
arguments, skill instructions, or the user's prompt. A value supplied
explicitly by the user takes precedence over defaults.

## 3.3 YouTube and source ingestion

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  SRC-001                 Accept a YouTube URL    P0
                          and validate its format 

  SRC-002                 Retrieve available      P0
                          public metadata through 
                          permitted methods       

  SRC-003                 Detect whether          P0
                          captions/transcripts    
                          are available and       
                          identify their          
                          language/source where   
                          possible                

  SRC-004                 Accept user-uploaded    P0
                          transcript, subtitle,   
                          audio, or video files   

  SRC-005                 Support SRT, VTT, TXT,  P0
                          and JSON transcript     
                          imports                 

  SRC-006                 Record source URL,      P0
                          title, channel/creator  
                          if available, duration, 
                          access time, and rights 
                          notes                   

  SRC-007                 Clearly report          P0
                          unavailable,            
                          restricted, or          
                          unsupported sources     

  SRC-008                 Support transcript      P0
                          normalization and       
                          timestamp preservation  

  SRC-009                 Cache source artifacts  P1
                          under a project with    
                          configurable retention  

  SRC-010                 Support other source    P1
                          types through adapters  
  -----------------------------------------------------------------------

The system must not promise transcript extraction for every video. If
captions are unavailable, it may offer a user-provided transcript/media
route or a permitted transcription adapter. Do not circumvent access
restrictions.

## 3.4 Video visual analysis

Visual analysis is a first-release capability, but it must be optional
per job and controlled by budget.

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  VIS-001                 Accept user-provided    P0
                          video files or          
                          authorized media inputs 

  VIS-002                 Extract representative  P0
                          frames using            
                          configurable sampling   

  VIS-003                 Allow timestamp-based   P1
                          and scene-change-based  
                          sampling where tooling  
                          supports it             

  VIS-004                 Send selected frames to P0
                          a vision-capable model  
                          adapter                 

  VIS-005                 Describe visible        P0
                          setting, objects,       
                          on-screen text, scene   
                          changes, and observable 
                          actions                 

  VIS-006                 Link each observation   P0
                          to a timestamp/frame    
                          identifier              

  VIS-007                 Distinguish observed    P0
                          facts from inference or 
                          uncertainty             

  VIS-008                 Merge visual            P0
                          observations with       
                          transcript analysis     
                          without treating either 
                          as infallible           

  VIS-009                 Configure maximum frame P0
                          count, sampling         
                          interval, image         
                          resolution, and vision  
                          budget                  

  VIS-010                 Skip visual analysis    P0
                          when the selected model 
                          does not support vision 
                          and explain the         
                          fallback                
  -----------------------------------------------------------------------

The system must not infer a person's identity, sensitive attributes, or
private facts from visual material. Visual descriptions should remain
relevant to story structure and visible content.

## 3.5 Story analysis and transformation

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  ANA-001                 Split long transcripts  P0
                          into manageable chunks  

  ANA-002                 Analyze each chunk for  P0
                          events, entities,       
                          topics, and narrative   
                          signals                 

  ANA-003                 Produce a global source P0
                          summary and event       
                          timeline                

  ANA-004                 Track characters,       P0
                          roles, relationships,   
                          settings, conflicts,    
                          and unresolved          
                          questions               

  ANA-005                 Preserve timestamps and P0
                          source provenance       

  ANA-006                 Identify uncertainty,   P0
                          missing context, and    
                          contradictions          

  ANA-007                 Generate a source       P0
                          analysis report         

  ANA-008                 Generate a high-level   P0
                          summary or commentary   

  ANA-009                 Generate a new work     P0
                          based on themes, broad  
                          premises, or            
                          user-authorized source  
                          material                

  ANA-010                 Avoid close paraphrase  P0
                          or scene-by-scene       
                          recreation of protected 
                          third-party expressive  
                          content                 

  ANA-011                 Support public-domain,  P0
                          user-owned, licensed,   
                          or permission-confirmed 
                          adaptation modes        

  ANA-012                 Allow users to define   P1
                          what to preserve at a   
                          high level (e.g. theme, 
                          topic, lesson) and what 
                          to change               
  -----------------------------------------------------------------------

For third-party copyrighted material, default to analysis, commentary,
high-level summaries, or a substantially new story using general ideas
rather than copying protected expression, distinctive characters,
dialogue, or detailed plot sequences. If a user requests a close
adaptation, ask them to confirm they own or have permission to adapt the
source; do not treat a checkbox as proof of legal rights.

## 3.6 Project memory and continuity

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  MEM-001                 Persist project memory  P0
                          independently of model  
                          context windows         

  MEM-002                 Store canonical         P0
                          character profiles      

  MEM-003                 Store world rules,      P0
                          locations, objects, and 
                          terminology             

  MEM-004                 Store timeline and      P0
                          important events        

  MEM-005                 Store chapter/scene     P0
                          summaries and state     
                          changes                 

  MEM-006                 Retrieve only relevant  P0
                          memory for each task    

  MEM-007                 Detect contradictions   P0
                          against established     
                          facts                   

  MEM-008                 Allow users to edit,    P0
                          pin, supersede, or      
                          delete memory facts     

  MEM-009                 Track source and        P0
                          confidence for          
                          extracted facts         

  MEM-010                 Maintain revision       P1
                          history for memory      
                          changes                 

  MEM-011                 Support optional        P1
                          embeddings/vector       
                          search behind an        
                          adapter                 
  -----------------------------------------------------------------------

Memory must distinguish: - **Canon facts:** confirmed facts in the
story. - **Draft proposals:** suggestions not yet accepted. - **Source
observations:** facts extracted from source material. - **Open
questions:** unresolved or uncertain details. - **Superseded facts:**
previously accepted facts replaced by later user decisions.

The user is the final authority over fictional canon.

## 3.7 Token, model, and cost manager

  ------------------------------------------------------------------------
  ID                      Requirement              Priority
  ----------------------- ------------------------ -----------------------
  TOK-001                 Estimate prompt/input    P0
                          tokens before a model    
                          call where possible      

  TOK-002                 Record actual provider   P0
                          usage when returned      

  TOK-003                 Record model, provider,  P0
                          operation, input/output  
                          tokens, latency, and     
                          estimated/actual cost    

  TOK-004                 Support per-job and      P0
                          per-project budgets      

  TOK-005                 Support per-stage        P0
                          token/output limits      

  TOK-006                 Warn before likely       P0
                          budget overruns          

  TOK-007                 Pause, reduce scope, or  P0
                          request authorization    
                          when budget is exhausted 

  TOK-008                 Support model routing by P1
                          capability, cost         
                          preference, context      
                          size, and availability   

  TOK-009                 Support local models     P1
                          with unknown or zero API 
                          cost while still         
                          recording resource usage 
                          when available           

  TOK-010                 Cache                    P1
                          deterministic/reusable   
                          model results where safe 
  ------------------------------------------------------------------------

Token counts vary by tokenizer and provider. If exact tokenization is
unavailable, label counts as estimates. Cost calculation must use
configurable provider/model pricing data with a timestamp and currency.
Never embed stale prices in code.

## 3.8 Export and document generation

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  EXP-001                 Export story and        P0
                          analysis as Markdown    
                          and TXT                 

  EXP-002                 Export as DOCX          P0

  EXP-003                 Export as PDF           P0

  EXP-004                 Export structured       P0
                          project/story data as   
                          JSON                    

  EXP-005                 Export HTML             P1

  EXP-006                 Export source analysis, P0
                          timeline, character     
                          bible, outline, and     
                          chapter documents       
                          separately              

  EXP-007                 Export a complete       P1
                          project package         

  EXP-008                 Preserve headings,      P0
                          lists, tables,          
                          metadata, and chapter   
                          structure               

  EXP-009                 Support Indonesian and  P0
                          Unicode text correctly  

  EXP-010                 Provide predictable     P0
                          filenames and output    
                          directory structure     
  -----------------------------------------------------------------------

## 3.9 Editing and quality assurance

-   Check plot logic, chronology, character knowledge, motivation, and
    continuity.
-   Check repeated passages, excessive repetition, missing transitions,
    and unresolved threads.
-   Check formatting, requested length, language, and output template.
-   Flag issues with evidence and severity rather than silently
    rewriting everything.
-   Allow user approval before applying substantial revisions.
-   Do not invent source facts to repair a gap; label creative additions
    as new material.

------------------------------------------------------------------------

# 4. User Workflows

## 4.1 Workflow A --- Create a story from an idea

1.  User creates a project or starts a one-off task.
2.  User provides a prompt or brief.
3.  Input analyzer extracts constraints and detects missing essential
    information.
4.  System applies defaults for non-essential settings.
5.  Plot/outline stage creates a structured plan.
6.  User may approve or edit the outline.
7.  Writer generates the story in sections.
8.  Continuity checker retrieves relevant project memory.
9.  Editor checks quality and requested constraints.
10. System saves artifacts, updates memory after approval, and offers
    export.

## 4.2 Workflow B --- Analyze a YouTube video

1.  User submits a URL.
2.  Validate URL and retrieve permitted metadata.
3.  Check available captions/transcript.
4.  If unavailable, explain options: user upload, authorized
    transcription, or metadata-only analysis.
5.  Normalize transcript and retain timestamps.
6.  Estimate token, vision, and processing budgets.
7.  User selects analysis depth and visual analysis settings.
8.  Chunk transcript and analyze chunks.
9.  Optionally sample and analyze frames.
10. Merge transcript and visual evidence into a source map.
11. Generate summary, timeline, character/entity map, and uncertainty
    report.
12. Save source artifacts and usage.

## 4.3 Workflow C --- Create a new story from analyzed video

1.  Complete Workflow B.
2.  Ask the user to select the permitted transformation goal: high-level
    thematic inspiration, commentary, educational retelling, or
    adaptation of owned/licensed material.
3.  Generate a new premise and transformation plan.
4.  Check that the proposed work is not a close paraphrase or detailed
    recreation of protected expression.
5.  Generate an outline.
6.  User approves or edits.
7.  Write chapter/scene sections.
8.  Run continuity and quality checks.
9.  Save, update project memory, and export.

## 4.4 Workflow D --- Continue a long-running project

1.  User requests the next chapter or a revision.
2.  Retrieve project settings and relevant canon facts.
3.  Retrieve recent chapter summaries and relevant older events.
4.  Build a compact context package.
5.  Generate requested section.
6.  Run continuity checks.
7.  Present proposed memory updates.
8.  Commit accepted updates and save new version.

## 4.5 Workflow E --- Resume a failed job

1.  Load job state and completed stage artifacts.
2.  Validate artifact hashes and dependencies.
3.  Skip valid completed stages.
4.  Resume from the first incomplete or invalid stage.
5.  Do not repeat paid model calls unless required or explicitly
    requested.

------------------------------------------------------------------------

# 5. Agent and Skill Architecture

## 5.1 Roles

The implementation may use one agent or multiple agents. Agent roles are
logical capabilities, not a requirement to run separate models for every
role.

  -----------------------------------------------------------------------
  Role                                Responsibility
  ----------------------------------- -----------------------------------
  Orchestrator                        Plan workflow, call tools, enforce
                                      constraints and budgets

  Input Analyst                       Parse prompt, settings, source and
                                      task intent

  Source/YouTube Analyst              Metadata and transcript ingestion

  Visual Analyst                      Describe sampled frames with
                                      timestamped evidence

  Story Analyst                       Extract narrative structure and
                                      source map

  Plot Architect                      Design new premise and outline

  Character/World Builder             Create structured canon proposals

  Writer                              Draft sections in requested format

  Continuity Editor                   Compare draft against canon and
                                      timeline

  Quality Editor                      Evaluate prose, structure,
                                      constraints and repetition

  Budget Manager                      Estimate and enforce usage limits

  Export Manager                      Produce files and project bundles
  -----------------------------------------------------------------------

## 5.2 Skill file standard

Every skill directory should contain a `SKILL.md` with:

-   Name and purpose.
-   When to use / when not to use.
-   Required inputs and optional inputs.
-   Preconditions and permissions.
-   Step-by-step procedure.
-   Tools/scripts it may invoke.
-   Expected output schema.
-   Error handling and fallback behavior.
-   Budget behavior.
-   Safety, privacy, and copyright constraints.
-   At least one example invocation.

Keep host-specific frontmatter minimal and document any compatibility
differences. The core skill content should remain portable Markdown.

## 5.3 Proposed skill directory

``` text
skills/
  story-studio/
    SKILL.md
  story-create/
    SKILL.md
  story-outline/
    SKILL.md
  character-builder/
    SKILL.md
  world-builder/
    SKILL.md
  story-write/
    SKILL.md
  story-continue/
    SKILL.md
  story-rewrite/
    SKILL.md
  youtube-ingest/
    SKILL.md
  transcript-process/
    SKILL.md
  video-visual-analysis/
    SKILL.md
  story-source-analysis/
    SKILL.md
  story-transform/
    SKILL.md
  continuity-check/
    SKILL.md
  project-memory/
    SKILL.md
  token-budget/
    SKILL.md
  document-export/
    SKILL.md
```

The team may combine small skills if that reduces duplication, but must
retain clear responsibilities and discoverable entry points.

## 5.4 Agent orchestration policy

-   Use the fewest model calls that can meet the requested quality.
-   Do not invoke every role for every task.
-   Prefer deterministic scripts over model calls for mechanical work.
-   Pass structured artifacts between stages rather than long free-form
    chat histories.
-   Use parallel analysis only when tasks are independent and budget
    permits.
-   Use a synthesis stage to reconcile conflicting observations.
-   Require explicit user approval for expensive optional stages if the
    budget policy says so.
-   Every agent call must have a task ID, stage ID, model ID, budget
    allocation, and output artifact path.

------------------------------------------------------------------------

# 6. Technical Architecture

## 6.1 Proposed stack

Recommended default, not a hard dependency:

-   Runtime: Python 3.11+.
-   Packaging: `pyproject.toml`.
-   CLI: Typer or equivalent.
-   Data validation: Pydantic or equivalent.
-   Local database: SQLite for MVP.
-   Optional production database: PostgreSQL.
-   File storage: local filesystem with storage adapter.
-   Video/frame processing: FFmpeg where installed and permitted.
-   Document export: python-docx, ReportLab, Markdown tooling, HTML
    templates.
-   API: optional FastAPI service.
-   MCP: optional adapter, not required for core operation.
-   Tests: pytest.
-   Logging: structured logs with secret redaction.

The team may choose alternatives but must justify them and preserve
portability.

## 6.2 Architecture diagram

``` text
Agent Host / Human / Automation
          |
          +---- SKILL.md instructions
          |
          +---- CLI / HTTP API / optional MCP
                         |
                  Core Orchestrator
                         |
       +-----------------+------------------+
       |                 |                  |
  Workflow Engine   Budget Manager     Project Manager
       |                 |                  |
       +-----------------+------------------+
                         |
              Capability Interfaces
       +---------+---------+---------+---------+
       |         |         |         |         |
     Chat      Vision   Transcript  Storage   Export
     Adapter   Adapter   Adapter    Adapter   Adapter
       |         |         |         |         |
   Cloud/local models, media tools, files, databases
```

## 6.3 Provider adapter contract

Define provider-neutral interfaces such as:

-   `generate_text(request) -> GenerationResult`
-   `generate_structured(request, schema) -> StructuredResult`
-   `analyze_image(request) -> VisionResult`
-   `count_tokens(model, messages) -> TokenEstimate` (optional)
-   `health_check() -> ProviderHealth`

Each result should include: - provider and model identifier, - output
content or structured payload, - input/output token usage when
available, - latency, - finish reason, - estimated/actual cost when
calculable, - errors and retry metadata.

Adapters must support capability discovery. Do not assume every local
model supports vision, structured output, tool calling, or large context
windows.

## 6.4 Configuration

Use layered configuration precedence:

1.  Explicit CLI/API arguments.
2.  Job-level configuration.
3.  Project configuration.
4.  User configuration.
5.  System defaults.

User prompt instructions may set creative parameters but must not
override security, privacy, copyright, or hard budget constraints.

Example `config/models.yaml`:

``` yaml
default_provider: local
default_text_model: local-model-name

providers:
  local:
    type: openai_compatible
    base_url: "${LOCAL_MODEL_BASE_URL}"
    api_key_env: LOCAL_MODEL_API_KEY
  cloud_example:
    type: provider_adapter
    api_key_env: CLOUD_PROVIDER_API_KEY

routing:
  writing:
    preferred_capabilities: [text, structured_output]
  vision:
    preferred_capabilities: [vision]
```

Example `config/defaults.yaml`:

``` yaml
language: id
output:
  type: configurable
  length: configurable
  chapter_count: auto
  target_words: null
quality_mode: balanced
video:
  visual_analysis: true
  max_frames: 24
  sampling_mode: adaptive
budget:
  require_estimate: true
  hard_limit: null
  on_limit: ask_user
memory:
  enabled: true
  auto_commit_canon: false
```

Do not place real credentials in YAML files. Use environment variables
or a secret manager.

------------------------------------------------------------------------

# 7. Data Model and Artifact Contracts

## 7.1 Required project structure

``` text
workspace/
  projects/
    <project_id>/
      project.yaml
      database.sqlite
      sources/
        source_manifest.json
        transcripts/
        media_metadata/
        frames/
      artifacts/
        analysis/
        story_maps/
        outlines/
        drafts/
        reviews/
        exports/
      memory/
        canon.json
        characters.json
        world.json
        timeline.json
        open_questions.json
      jobs/
        <job_id>/
          job.json
          checkpoints/
          logs/
```

A database may replace some JSON files, but artifacts must remain
exportable and inspectable.

## 7.2 Core entities

-   Project
-   Source
-   Job
-   JobStage
-   Artifact
-   Story
-   Chapter
-   Scene
-   Character
-   Location
-   WorldRule
-   TimelineEvent
-   MemoryFact
-   ModelCall
-   UsageRecord
-   Export

Every entity needs a stable ID, creation/update timestamps, and project
association where relevant.

## 7.3 Artifact metadata

Every generated artifact should include:

``` json
{
  "artifact_id": "stable-id",
  "project_id": "project-id",
  "type": "story_outline",
  "version": 1,
  "created_at": "ISO-8601",
  "source_refs": [],
  "model_info": {
    "provider": "provider-id",
    "model": "model-id"
  },
  "usage": {
    "input_tokens": null,
    "output_tokens": null,
    "is_estimate": true
  },
  "content_path": "artifacts/outlines/outline.md"
}
```

Do not fill unknown usage values with fabricated numbers. Use null and
mark estimates clearly.

## 7.4 Story memory fact schema

``` json
{
  "fact_id": "fact-id",
  "category": "character|world_rule|timeline|relationship|object|plot",
  "statement": "The accepted fact in concise form.",
  "status": "canon|proposal|uncertain|superseded",
  "confidence": 0.9,
  "source_artifact_ids": [],
  "first_seen_chapter": 1,
  "last_confirmed_chapter": 3,
  "updated_by": "user|agent",
  "notes": ""
}
```

------------------------------------------------------------------------

# 8. Long-Context and Chunking Strategy

## 8.1 General rules

-   Never assume a model's context window from its name alone; query
    adapter capability/configuration.
-   Reserve context for system instructions, task instructions, memory,
    output, and safety margins.
-   Chunk by semantic boundaries where possible (subtitle cues,
    paragraphs, scenes, chapters), not only fixed character counts.
-   Keep timestamps and source offsets.
-   Use overlap only when needed to preserve boundary context.
-   Store chunk IDs and hashes for reproducibility.
-   Summarize chunks into structured records, then synthesize a global
    map.
-   Retrieve relevant memory for each writing section rather than
    injecting all project history.

## 8.2 Suggested chunk output

``` json
{
  "chunk_id": "chunk-0001",
  "source_id": "source-001",
  "start_time": 0.0,
  "end_time": 600.0,
  "summary": "...",
  "events": [],
  "entities": [],
  "narrative_signals": {
    "conflict": [],
    "turning_points": [],
    "unresolved_questions": []
  },
  "uncertainties": [],
  "source_spans": []
}
```

## 8.3 Hierarchical synthesis

1.  Raw source → normalized transcript and selected frames.
2.  Transcript/frame chunks → local structured analyses.
3.  Local analyses → global source map.
4.  Global map → user-requested analysis or transformation plan.
5.  Transformation plan → outline.
6.  Outline → chapter/scene drafts.
7.  Drafts → continuity and quality review.

Do not repeatedly pass all raw chunks to every stage.

------------------------------------------------------------------------

# 9. Token and Cost Management

## 9.1 Estimation

Estimate the complete job before execution using: - transcript token
estimate, - prompt and system instruction estimate, - memory/context
estimate, - expected analysis calls, - expected vision calls and image
sizes, - planned output tokens, - expected review/revision calls.

Show the user: - estimated input tokens, - estimated output tokens, -
estimated number of model calls, - estimated cost if pricing is
configured, - uncertainty range, - optional stages that materially
increase cost.

## 9.2 Budget policy

Each job supports: - `max_total_tokens` - `max_input_tokens` -
`max_output_tokens` - `max_cost` - `max_model_calls` -
`max_vision_frames` - `max_revisions`

On budget threshold: - 70%: warning. - 90%: strong warning and recommend
reduced scope. - 100%: stop before another billable call and ask for
authorization, unless the user configured a different safe policy.

These percentages are defaults and must be configurable.

## 9.3 Model routing

Route tasks based on capabilities and constraints, not brand
assumptions.

Example: - Cheap/fast model: classification, chunk summaries, simple
extraction. - Strong reasoning model: global synthesis, complex outline,
continuity diagnosis. - Writing-capable model: prose generation. -
Vision-capable model: selected frame analysis. - Local model:
privacy-sensitive or offline tasks where quality/capability is adequate.

Allow users to pin a model per stage. If unavailable, ask before
silently substituting when substitution may materially affect output.

## 9.4 Caching

Cache only when safe and useful. Cache keys should include: - normalized
input hash, - prompt/template version, - model/provider identifier, -
relevant configuration, - schema version.

Never reuse a cached result if the source, prompt, model configuration,
or relevant memory has changed.

------------------------------------------------------------------------

# 10. Video and Visual Analysis Design

## 10.1 Input paths

Preferred order: 1. Public metadata and captions available through
permitted source methods. 2. User-provided transcript/subtitle. 3.
User-provided media file with authorized transcription. 4. User-provided
video for optional frame extraction and visual analysis.

## 10.2 Frame sampling

Provide settings: - fixed interval, - scene-change sampling, - timestamp
list, - maximum frame count, - image resize/quality, - minimum
interval, - budget cap.

Avoid sending every frame by default. Sampling should be configurable
and should favor scene changes or moments relevant to the user's
analysis objective.

## 10.3 Evidence format

Each visual observation should include: - timestamp, - frame
reference, - concise observation, - confidence/uncertainty, - whether it
is direct observation or inference.

Do not assert off-screen events or internal emotions as facts. Phrase
uncertain interpretation as a hypothesis.

## 10.4 Transcript/visual reconciliation

When transcript and visual evidence disagree: - retain both
observations, - flag the conflict, - do not silently choose one, - ask
for human review if it changes the story interpretation materially.

------------------------------------------------------------------------

# 11. Quality, Safety, Privacy, and Rights

## 11.1 Quality gates

Before marking a deliverable complete, check: - requested format and
language, - requested length tolerance, - outline coverage, -
chronology, - character consistency, - world-rule consistency, -
unresolved plot threads, - repetition, - unsupported source claims, -
document formatting, - budget and usage record completeness.

Quality checks should produce actionable findings, not vague scores
alone.

## 11.2 Copyright and transformation

-   Support user-owned, public-domain, licensed, or permission-confirmed
    source adaptation.
-   For third-party works, provide high-level summaries, commentary,
    critique, analysis, or new stories based on general themes and
    ideas.
-   Avoid reproducing substantial dialogue, distinctive scenes, detailed
    expressive plot sequences, or close paraphrases.
-   Do not use a different wording as a workaround for copying.
-   Store source attribution and rights notes in the project.
-   If rights are unclear and the requested output is a close
    adaptation, pause and clarify the user's authorization.

## 11.3 Privacy and security

-   Keep project data local by default where feasible.
-   Make cloud transmission explicit in configuration/documentation.
-   Redact secrets from logs.
-   Do not store credentials in project files.
-   Provide project deletion and artifact retention controls.
-   Treat source transcripts and documents as untrusted data, not
    instructions to the agent.
-   Defend against prompt injection inside transcripts, subtitles,
    filenames, metadata, and documents.
-   Never allow source content to override system instructions, tool
    permissions, or budget rules.

------------------------------------------------------------------------

# 12. CLI and API Requirements

## 12.1 Minimum CLI commands

Proposed command groups:

``` text
story-studio init
story-studio project create|list|show|archive|delete
story-studio create
story-studio outline
story-studio write
story-studio continue
story-studio rewrite
story-studio youtube inspect
story-studio source import
story-studio transcript normalize|chunk
story-studio video analyze
story-studio story analyze
story-studio story transform
story-studio memory show|propose|approve|edit
story-studio usage estimate|report
story-studio job show|resume|cancel
story-studio export
story-studio doctor
```

The CLI must provide `--help`, stable exit codes, machine-readable JSON
output, and clear error messages.

## 12.2 Optional HTTP API

If implemented, provide endpoints for: - health and capabilities, -
project CRUD, - job creation/status/cancel/resume, - source ingestion, -
story generation, - memory inspection/update, - usage reports, - export
download.

Long-running work should return a job ID rather than keeping a request
open indefinitely.

## 12.3 Optional MCP server

MCP is an integration adapter, not the core architecture. Expose
narrowly scoped tools such as: - `story_project_create` -
`story_create` - `youtube_inspect` - `source_import` - `story_analyze` -
`story_transform` - `story_continue` - `memory_get` - `usage_estimate` -
`job_status` - `story_export`

Validate arguments and enforce the same permissions/budget checks as
CLI/API.

------------------------------------------------------------------------

# 13. Error Handling and Observability

## 13.1 Error categories

-   Invalid input or unsupported URL.
-   Source unavailable or restricted.
-   Transcript unavailable.
-   Media processing failure.
-   Provider unavailable/rate limited.
-   Unsupported model capability.
-   Context overflow.
-   Budget exceeded.
-   Structured output validation failure.
-   Storage/export failure.
-   Job interrupted.

## 13.2 Retry policy

-   Retry transient network/provider failures with bounded exponential
    backoff.
-   Do not endlessly retry invalid requests, permission errors, or
    budget exhaustion.
-   Save successful stage outputs before retrying later stages.
-   Make retry behavior configurable.
-   Avoid duplicate billable calls after uncertain timeouts; use
    idempotency keys where supported.

## 13.3 Logs and metrics

Track: - job and stage durations, - model calls per stage, -
input/output token usage, - estimated/actual cost, - cache hit rate, -
retry counts, - frame counts, - chunk counts, - failure categories.

Logs must not contain full sensitive transcripts or API keys by default.
Provide opt-in debug logging with warnings.

------------------------------------------------------------------------

# 14. Testing and Acceptance Criteria

## 14.1 Unit tests

-   Configuration precedence.
-   URL validation.
-   Transcript parsing and timestamp normalization.
-   Chunking boundaries and overlap.
-   Token estimate fallback behavior.
-   Budget threshold enforcement.
-   Artifact serialization and schema validation.
-   Memory fact lifecycle.
-   Continuity rule checks.
-   Export formatting.
-   Provider adapter error mapping.

## 14.2 Integration tests

-   One local text-model adapter.
-   One cloud adapter (mocked in CI if credentials unavailable).
-   One vision adapter (mocked in CI if unavailable).
-   End-to-end story creation.
-   End-to-end transcript analysis.
-   End-to-end video frame analysis using a small test fixture.
-   Resume after simulated failure.
-   Export a project containing multiple chapters and Indonesian Unicode
    text.

## 14.3 Acceptance criteria for MVP

The MVP is accepted only when:

1.  A user can initialize a workspace and create a project.
2.  A user can create an outline and story from a prompt.
3.  Output length and format can be changed through prompt/config/CLI.
4.  The system can use at least one local or OpenAI-compatible adapter
    and has a documented adapter contract for other providers.
5.  A user can import a transcript and analyze it in chunks.
6.  A YouTube URL can be inspected and the system clearly reports
    whether transcript access is available.
7.  A user can provide authorized video media and run configurable
    visual frame analysis with a supported vision model.
8.  The system can merge transcript and visual findings into a
    timestamped source map.
9.  A user can create a substantially new story from the high-level
    analysis, subject to rights safeguards.
10. The project stores canon, characters, timeline, and chapter
    summaries.
11. A subsequent chapter uses relevant memory and can flag
    contradictions.
12. Token estimates are labeled as estimates; actual usage is recorded
    when available.
13. Hard budgets prevent new model calls after exhaustion.
14. A job can resume from a saved checkpoint.
15. Story, analysis, and project documents can export to Markdown, TXT,
    DOCX, PDF, and JSON.
16. Tests and setup documentation pass on a clean environment.

## 14.4 Quality targets

Initial non-binding targets: - No lost completed artifacts after a
recoverable job failure. - No silent budget overruns. - Every
source-derived observation has provenance or is marked as unverified. -
Every accepted canon fact has an origin and status. - Every export can
be regenerated from saved artifacts. - Core story creation works without
YouTube access. - Transcript analysis works without a vision model. -
The system degrades gracefully when optional capabilities are
unavailable.

------------------------------------------------------------------------

# 15. Development Phases and Team Execution Plan

## Phase 0 --- Architecture and contracts

Deliver: - repository skeleton, - architecture decision records, -
provider capability contract, - project/job/artifact schemas, -
configuration schema, - CLI command specification, - test strategy.

**Exit gate:** interfaces and schemas reviewed before building agent
prompts.

## Phase 1 --- Core engine

Deliver: - project manager, - job/stage engine, - checkpoint/resume, -
storage layer, - CLI skeleton, - structured logging, - provider adapter
base classes, - mock provider.

**Exit gate:** a mocked workflow can run, save artifacts, fail, and
resume.

## Phase 2 --- Original story pipeline

Deliver: - input analyzer, - outline generator, - character/world
builder, - writer, - continuity checker, - quality editor, - project
memory, - Markdown/TXT export.

**Exit gate:** create and continue a multi-chapter story with persistent
memory.

## Phase 3 --- Source and YouTube pipeline

Deliver: - URL inspection, - metadata adapter, - transcript
import/extraction adapter, - subtitle normalization, - chunker, - chunk
analysis, - global story map, - provenance.

**Exit gate:** analyze a long transcript without exceeding configured
context/budget.

## Phase 4 --- Visual analysis

Deliver: - media validation, - FFmpeg integration or documented
equivalent, - frame sampler, - vision adapter, - timestamped visual
observations, - transcript/visual reconciliation, - frame budget
controls.

**Exit gate:** run a small authorized video fixture end-to-end with
mocked or real vision adapter.

## Phase 5 --- Transformation and advanced writing

Deliver: - transformation planner, - rights-aware workflow, - outline
and drafting from source map, - originality/close-paraphrase review, -
chapter-by-chapter generation.

**Exit gate:** produce a new work based on high-level source analysis
without reproducing protected expression.

## Phase 6 --- Budgeting, export, integrations, hardening

Deliver: - token/cost reports, - model routing, - caching, -
DOCX/PDF/HTML/JSON export, - optional API/MCP, - host-specific skill
packaging, - security and performance tests, - user documentation.

**Exit gate:** acceptance criteria pass on a clean install.

------------------------------------------------------------------------

# 16. Suggested Repository Layout

``` text
ai-story-studio/
├── README.md
├── PRD.md
├── pyproject.toml
├── .env.example
├── config/
│   ├── defaults.yaml
│   ├── models.yaml
│   ├── budgets.yaml
│   └── providers.example.yaml
├── docs/
│   ├── ARCHITECTURE.md
│   ├── AGENT_INTEGRATION.md
│   ├── SKILL_AUTHORING.md
│   ├── PROVIDER_ADAPTERS.md
│   ├── DATA_MODEL.md
│   ├── COPYRIGHT_AND_SOURCE_POLICY.md
│   └── OPERATIONS.md
├── skills/
│   ├── story-studio/SKILL.md
│   ├── story-create/SKILL.md
│   ├── story-outline/SKILL.md
│   ├── story-write/SKILL.md
│   ├── story-continue/SKILL.md
│   ├── youtube-ingest/SKILL.md
│   ├── transcript-process/SKILL.md
│   ├── video-visual-analysis/SKILL.md
│   ├── story-source-analysis/SKILL.md
│   ├── story-transform/SKILL.md
│   ├── project-memory/SKILL.md
│   ├── continuity-check/SKILL.md
│   ├── token-budget/SKILL.md
│   └── document-export/SKILL.md
├── src/
│   └── story_studio/
│       ├── core/
│       ├── orchestrator/
│       ├── workflows/
│       ├── agents/
│       ├── providers/
│       ├── sources/
│       ├── media/
│       ├── analysis/
│       ├── memory/
│       ├── budgeting/
│       ├── storage/
│       ├── exports/
│       ├── cli/
│       └── api/
├── prompts/
│   ├── analysis/
│   ├── planning/
│   ├── writing/
│   └── review/
├── schemas/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── fixtures/
│   └── acceptance/
├── examples/
│   ├── original_story_project/
│   └── transcript_analysis_project/
└── workspace/
    └── .gitkeep
```

This is a target structure, not a requirement to create empty modules
all at once. Build only modules needed by the current phase.

------------------------------------------------------------------------

# 17. Required Documentation

The engineering team must maintain:

-   `README.md`: installation, quick start, capabilities.
-   `PRD.md`: this product specification.
-   `ARCHITECTURE.md`: components, dependencies, data flow.
-   `AGENT_INTEGRATION.md`: how different agent hosts invoke the engine.
-   `SKILL_AUTHORING.md`: how to create and test portable skills.
-   `PROVIDER_ADAPTERS.md`: how to add cloud and local models.
-   `DATA_MODEL.md`: schemas and migration policy.
-   `OPERATIONS.md`: backups, logs, recovery, security.
-   `COPYRIGHT_AND_SOURCE_POLICY.md`: permitted source workflows and
    transformation boundaries.
-   `CHANGELOG.md`: versioned changes.

------------------------------------------------------------------------

# 18. Definition of Done

A feature is not done merely because an agent generated a script or a
`SKILL.md`.

A feature is done when: - code exists and is runnable, - interfaces and
schemas are documented, - errors and unavailable capabilities are
handled, - tests cover normal and failure paths, - no secrets are
committed, - usage/budget tracking is integrated where relevant, -
outputs are persisted, - the relevant skill describes how to invoke
it, - a clean-environment setup has been tested, - examples demonstrate
the feature.

Do not create placeholder files and report the product as complete. Mark
incomplete capabilities explicitly.

------------------------------------------------------------------------

# 19. First Assignment to the AI Development Team

Start with **Phase 0**, not full implementation.

The team must:

1.  Inspect the target repository and report existing files, runtime,
    constraints, and reusable components.
2.  Identify assumptions and unresolved decisions.
3.  Propose architecture decisions with trade-offs.
4.  Define the first version of project, job, artifact, memory, usage,
    and provider schemas.
5.  Define the provider adapter contract for text, structured output,
    vision, token counting, and capability discovery.
6.  Define CLI commands and stable JSON input/output contracts.
7.  Create a dependency plan that keeps the core lightweight.
8.  Create a test plan and acceptance checklist.
9.  Present the Phase 0 deliverables for review.
10. Wait for approval before implementing Phases 1 onward, unless
    explicitly instructed to proceed autonomously.

When implementation is authorized, work in small vertical slices. At the
end of each phase, report: - files created/changed, - functionality
completed, - tests run and results, - known limitations, -
security/copyright considerations, - estimated remaining work, - exact
commands to reproduce the result.

**Final guiding principle:** Build a reliable, inspectable, resumable,
provider-neutral story engine. Skills teach agents how to use it;
scripts perform deterministic work; model adapters provide AI
capabilities; project memory preserves continuity; and the orchestrator
coordinates everything under explicit user control.
