using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Game.Core.Contracts;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;
using Game.Core.Services;
using Game.Core.Services.Reward;
using Godot;

namespace Game.Godot.Scripts.Reward;

/// <summary>
/// Godot RefCounted bridge owning a single authoritative <see cref="RewardProductionStateOwner"/>
/// and <see cref="RewardProductionCommandService"/> for standalone Reward sessions.
/// </summary>
/// <remarks>
/// Eliminates mutable GDScript dictionary state authority by projecting deep-copied immutable
/// Godot snapshots on every read and routing all claim, skip, preview, and route-return mutations
/// through governed Game.Core commands.
/// </remarks>
[GlobalClass]
public partial class RewardProductionSessionBridge : RefCounted
{
    public const string MapScenePath = "res://Game.Godot/Scenes/Map/Map.tscn";
    public const string RewardScenePath = "res://Game.Godot/Scenes/Reward.tscn";
    public const string SettlementScenePath = "res://Game.Godot/Scenes/Settlement.tscn";
    public const string DefaultAutosavePath = "user://autosave_slot.json";
    public const string EnvelopeSchemaVersion = "1.0.0";

    private static readonly UTF8Encoding Utf8NoBom = new(encoderShouldEmitUTF8Identifier: false);
    private static readonly string[] BlockedRecoveryOptions =
    {
        "ReturnToTitle",
        "StartNewRun",
    };

    private static readonly JsonDocumentOptions EnvelopeParseOptions = new()
    {
        MaxDepth = 32,
        CommentHandling = JsonCommentHandling.Disallow,
        AllowTrailingCommas = false,
    };

    private static readonly JsonSerializerOptions EnvelopeSerializerOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        WriteIndented = false,
    };

    public sealed class RewardEnvelopeValidationOutcome
    {
        public ContinueLoadValidationResult LoadValidation { get; init; } = new(false, "invalid_integrity", "Reward save validation failed.");
        public RewardContinueFailureCategory FailureCategory { get; init; } = RewardContinueFailureCategory.Corrupt;
        public IReadOnlyList<string> RecoveryOptions { get; init; } = BlockedRecoveryOptions;
        public RewardContinueValidationResult? CoreValidation { get; init; }
        internal RewardSessionContextEnvelope? SessionContext { get; init; }
        public string SavePointId { get; init; } = string.Empty;
        public string RunId { get; init; } = string.Empty;
    }

    internal sealed class PersistedConfigItem
    {
        public string Key { get; set; } = string.Empty;
        public string Kind { get; set; } = "null";
        public string? StringValue { get; set; }
        public long IntValue { get; set; }
        public double DoubleValue { get; set; }
        public bool BoolValue { get; set; }
    }

    internal sealed class PersistedCardEnvelope
    {
        public string Id { get; set; } = string.Empty;
        public string NameKey { get; set; } = string.Empty;
        public string DescriptionKey { get; set; } = string.Empty;
        public string Name { get; set; } = string.Empty;
        public string Description { get; set; } = string.Empty;
        public string DisplayName { get; set; } = string.Empty;
        public string DisplayDescription { get; set; } = string.Empty;
        public string ArtPath { get; set; } = string.Empty;
        public string Form { get; set; } = "Base";
        public string Rarity { get; set; } = "Common";
        public bool Selectable { get; set; } = true;
        public string Source { get; set; } = "shared-card-pool";
        public int OfferIndex { get; set; }
    }

    internal sealed class PersistedEntryEnvelope
    {
        public string EntryId { get; set; } = string.Empty;
        public string RewardType { get; set; } = string.Empty;
        public string Title { get; set; } = string.Empty;
        public string Tooltip { get; set; } = string.Empty;
        public string IconPath { get; set; } = string.Empty;
        public List<PersistedConfigItem> ConfigItems { get; set; } = new();
        public List<PersistedCardEnvelope> Cards { get; set; } = new();
        public string CardChoiceContextId { get; set; } = string.Empty;
        public string ResolutionState { get; set; } = "Unresolved";
    }

    internal sealed class PersistedSecondaryAutosave
    {
        public string RunId { get; set; } = string.Empty;
        public string SavePointId { get; set; } = string.Empty;
        public string SchemaVersion { get; set; } = string.Empty;
        public string StateJson { get; set; } = string.Empty;
        public DateTimeOffset SavedAt { get; set; }
    }

    internal sealed class PersistedRunStateEnvelope
    {
        public int Hp { get; set; } = 80;
        public int Gold { get; set; } = 180;
        public int Score { get; set; }
        public List<string> DeckCardIds { get; set; } = new();
        public List<string> RelicIds { get; set; } = new();
        public List<string> ConsumableIds { get; set; } = new();
        public int CompletedNodes { get; set; }
        public List<string> CompletedNodeIds { get; set; } = new();
    }

    internal sealed class RewardSessionContextEnvelope
    {
        public string ContextId { get; set; } = string.Empty;
        public string NodeId { get; set; } = string.Empty;
        public string NodeType { get; set; } = string.Empty;
        public int Floor { get; set; } = 1;
        public string RewardPoolId { get; set; } = string.Empty;
        public string Source { get; set; } = "shared-card-pool";
        public string PrimaryCardRewardType { get; set; } = string.Empty;
        public List<PersistedEntryEnvelope> Entries { get; set; } = new();
        public List<PersistedCardEnvelope> LegacyOffers { get; set; } = new();
        public List<PersistedSecondaryAutosave> SecondaryCardAutosaves { get; set; } = new();
        public PersistedRunStateEnvelope? RunState { get; set; }
    }

    private sealed class RunInventoryContextRecord
    {
        public string NodeId { get; set; } = string.Empty;
        public string NodeType { get; set; } = string.Empty;
        public int Floor { get; set; } = 1;
        public int Hp { get; set; } = 80;
        public int Gold { get; set; } = 180;
        public int Score { get; set; }
        public List<string> DeckCardIds { get; set; } = new();
        public List<string> RelicIds { get; set; } = new();
        public List<string> ConsumableIds { get; set; } = new();
        public int CompletedNodes { get; set; }
        public List<string> CompletedNodeIds { get; set; } = new();
    }

    private enum EntryResolutionState
    {
        Unresolved = 0,
        Claimed = 1,
        Skipped = 2,
    }

    private sealed class RewardCardRecord
    {
        public string Id { get; init; } = string.Empty;
        public string NameKey { get; init; } = string.Empty;
        public string DescriptionKey { get; init; } = string.Empty;
        public string Name { get; init; } = string.Empty;
        public string Description { get; init; } = string.Empty;
        public string DisplayName { get; init; } = string.Empty;
        public string DisplayDescription { get; init; } = string.Empty;
        public string ArtPath { get; init; } = string.Empty;
        public string Form { get; init; } = "Base";
        public string Rarity { get; init; } = "Common";
        public bool Selectable { get; init; } = true;
        public string Source { get; init; } = "shared-card-pool";
        public int OfferIndex { get; init; }
    }

    private sealed class RewardEntryRecord
    {
        public string EntryId { get; init; } = string.Empty;
        public string RewardType { get; init; } = string.Empty;
        public string Title { get; init; } = string.Empty;
        public string Tooltip { get; init; } = string.Empty;
        public string IconPath { get; init; } = string.Empty;
        public Dictionary<string, object?> Config { get; init; } = new(StringComparer.Ordinal);
        public List<RewardCardRecord> Cards { get; init; } = new();
        public string CardChoiceContextId { get; set; } = string.Empty;
        public OfferItem[] OfferItems { get; set; } = Array.Empty<OfferItem>();
        public EntryResolutionState ResolutionState { get; set; } = EntryResolutionState.Unresolved;

        public bool IsCardChoice => RewardType.EndsWith("_card_choice", StringComparison.Ordinal);
    }

    private sealed class RewardSessionRecord
    {
        public string RunId { get; init; } = string.Empty;
        public string ContextId { get; init; } = string.Empty;
        public string NodeId { get; set; } = string.Empty;
        public string NodeType { get; set; } = string.Empty;
        public string EncounterType { get; init; } = "normal";
        public bool IsBossEncounter { get; init; }
        public int FloorIndex { get; init; } = 1;
        public string RewardPoolId { get; init; } = string.Empty;
        public string Source { get; init; } = "shared-card-pool";
        public string PrimaryCardRewardType { get; init; } = string.Empty;
        public OfferProvenance Provenance { get; init; } = null!;
        public OfferItem[] PrimaryOfferItems { get; init; } = Array.Empty<OfferItem>();
        public List<RewardEntryRecord> Entries { get; init; } = new();
        public List<RewardCardRecord> LegacyOffers { get; init; } = new();
        public int ClaimWritebackCount { get; set; }
        public int SkipWritebackCount { get; set; }
        public int? LastPreviewSelectedIndex { get; set; }
        public bool SettledAutosaveWritten { get; set; }
    }

    private readonly Dictionary<string, RewardSessionRecord> _sessions = new(StringComparer.Ordinal);
    private string _autosavePath = DefaultAutosavePath;
    private bool _autosavePersistenceEnabled = true;
    private bool _simulateAtomicWriteFailure;
    private string _lastAutosaveWriteError = string.Empty;
    private string _lastWrittenSavePointId = string.Empty;
    private int _diskAutosaveWriteCount;
    private RunInventoryContextRecord _runContext = new();

    public RewardProductionStateOwner StateOwner { get; private set; }

    public RewardProductionCommandService CommandService { get; private set; }

    public string AutosavePath => _autosavePath;

    public string LastAutosaveWriteError => _lastAutosaveWriteError;

    public string LastWrittenSavePointId => _lastWrittenSavePointId;

    public int DiskAutosaveWriteCount => _diskAutosaveWriteCount;

    public RewardProductionSessionBridge()
    {
        StateOwner = new RewardProductionStateOwner();
        CommandService = new RewardProductionCommandService(StateOwner);
    }

    public bool HasSession(string contextId)
    {
        var key = NormalizeText(contextId);
        return !string.IsNullOrEmpty(key) && _sessions.ContainsKey(key);
    }

    public void SetAutosavePathOverride(string path)
    {
        _autosavePath = string.IsNullOrWhiteSpace(path) ? DefaultAutosavePath : path.Trim();
    }

    public void SetAutosavePersistenceEnabled(bool enabled)
    {
        _autosavePersistenceEnabled = enabled;
    }

    public void SetSimulateAtomicWriteFailureForTest(bool enabled)
    {
        _simulateAtomicWriteFailure = enabled;
    }

    public void SyncRunInventoryContext(global::Godot.Collections.Dictionary? runContext)
    {
        if (runContext is null)
        {
            return;
        }

        _runContext = new RunInventoryContextRecord
        {
            NodeId = ReadDictString(runContext, "node_id"),
            NodeType = ReadDictString(runContext, "node_type").ToLowerInvariant(),
            Floor = Math.Max(1, ReadDictInt(runContext, "floor", 1)),
            Hp = ReadDictInt(runContext, "hp", 80),
            Gold = ReadDictInt(runContext, "gold", 180),
            Score = ReadDictInt(runContext, "score", 0),
            DeckCardIds = ReadDictStringList(runContext, "deck_card_ids"),
            RelicIds = ReadDictStringList(runContext, "relic_ids"),
            ConsumableIds = ReadDictStringList(runContext, "consumable_ids"),
            CompletedNodes = Math.Max(0, ReadDictInt(runContext, "completed_nodes", 0)),
            CompletedNodeIds = ReadDictStringList(runContext, "completed_node_ids"),
        };
    }

    public void ClearRewardAutosaveSlotIfOwned()
    {
        try
        {
            var absPath = ResolveAbsoluteFilePath(_autosavePath);
            if (!File.Exists(absPath))
            {
                return;
            }

            var raw = File.ReadAllText(absPath, Encoding.UTF8).Trim();
            if (string.IsNullOrWhiteSpace(raw))
            {
                return;
            }

            using var doc = JsonDocument.Parse(raw, EnvelopeParseOptions);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                return;
            }

            if (doc.RootElement.TryGetProperty("save_point_id", out var sp)
                && sp.ValueKind == JsonValueKind.String
                && IsGovernedRewardSavePoint(sp.GetString()))
            {
                File.Delete(absPath);
            }
        }
        catch (Exception)
        {
            // Leave non-reward or unreadable autosave files untouched.
        }
    }

    public void StartNewRunSession()
    {
        _sessions.Clear();
        _runContext = new RunInventoryContextRecord();
        _lastAutosaveWriteError = string.Empty;
        _lastWrittenSavePointId = string.Empty;
        _diskAutosaveWriteCount = 0;
        StateOwner = new RewardProductionStateOwner();
        CommandService = new RewardProductionCommandService(StateOwner);
    }

    public void ResetForTest()
    {
        ClearRewardAutosaveSlotIfOwned();
        _simulateAtomicWriteFailure = false;
        StartNewRunSession();
    }

    public global::Godot.Collections.Dictionary EnterRewardSession(
        string runId,
        string contextId,
        global::Godot.Collections.Array entries,
        global::Godot.Collections.Array legacyOffers,
        string encounterType,
        bool isBossEncounter,
        int floorIndex,
        string rewardPoolId)
    {
        var normalizedRunId = NormalizeText(runId);
        if (string.IsNullOrEmpty(normalizedRunId))
        {
            normalizedRunId = "run-default";
        }

        var normalizedContextId = NormalizeText(contextId);
        if (string.IsNullOrEmpty(normalizedContextId))
        {
            return FailureResult(RewardCommandErrorCodes.InvalidContextId, "Reward context id must be non-empty.");
        }

        if (_sessions.TryGetValue(normalizedContextId, out var existing))
        {
            if (!string.Equals(existing.RunId, normalizedRunId, StringComparison.Ordinal))
            {
                return FailureResult(
                    RewardCommandErrorCodes.InvalidRunId,
                    $"Offer context '{normalizedContextId}' is owned by another run.");
            }

            var reEntry = CommandService.EnterAndLockOffers(
                existing.RunId,
                existing.ContextId,
                existing.PrimaryOfferItems,
                existing.Provenance,
                existing.EncounterType,
                existing.IsBossEncounter);
            if (!reEntry.IsSuccess)
            {
                return FailureResult(
                    reEntry.ErrorCode ?? RewardCommandErrorCodes.ContextNotFound,
                    reEntry.ErrorMessage ?? "Failed to re-enter locked reward session.");
            }

            return new global::Godot.Collections.Dictionary
            {
                { "ok", true },
                { "is_reentry", true },
                { "context_id", normalizedContextId },
                { "error_code", string.Empty },
                { "error_message", string.Empty },
                { "snapshot", GetImmutableSceneSnapshot(normalizedContextId) },
            };
        }

        var normalizedEncounterType = NormalizeEncounterType(encounterType, isBossEncounter);
        var effectiveIsBoss = isBossEncounter
            || string.Equals(normalizedEncounterType, "boss", StringComparison.Ordinal)
            || normalizedContextId.Contains(":boss", StringComparison.OrdinalIgnoreCase);

        var parsedEntries = ParseEntries(entries);
        var parsedLegacyOffers = ParseCards(legacyOffers);
        var primaryCardEntry = SelectPrimaryCardChoiceEntry(parsedEntries);

        var provenance = new OfferProvenance(
            SourceType: string.Equals(normalizedEncounterType, "event", StringComparison.Ordinal)
                ? OfferSourceType.Event
                : OfferSourceType.Reward,
            SourceId: string.IsNullOrWhiteSpace(rewardPoolId) ? normalizedContextId : rewardPoolId.Trim(),
            Act: 1,
            Floor: Math.Max(1, floorIndex),
            NodeId: normalizedContextId,
            Difficulty: 0,
            RngStream: RngStreamType.Offer,
            StreamPosition: ComputeDeterministicStreamPosition(normalizedContextId));

        OfferItem[] primaryItems;
        if (primaryCardEntry is not null && primaryCardEntry.Cards.Count > 0)
        {
            primaryCardEntry.CardChoiceContextId = normalizedContextId;
            primaryItems = BuildOfferItems(primaryCardEntry.RewardType, primaryCardEntry.Cards);
            primaryCardEntry.OfferItems = primaryItems;
        }
        else if (parsedLegacyOffers.Count > 0)
        {
            primaryItems = BuildOfferItems("legacy_card_choice", parsedLegacyOffers);
        }
        else
        {
            var syntheticType = parsedEntries.Count > 0 ? parsedEntries[0].RewardType : "reward_entry";
            primaryItems = new[]
            {
                new OfferItem(
                    OfferItemId: $"entry::{syntheticType}:0",
                    CardId: $"reward.entry.{syntheticType}",
                    Form: CardForm.Base,
                    Route: null,
                    Rarity: "Common"),
            };
        }

        var enterResult = CommandService.EnterAndLockOffers(
            normalizedRunId,
            normalizedContextId,
            primaryItems,
            provenance,
            normalizedEncounterType,
            effectiveIsBoss);
        if (!enterResult.IsSuccess)
        {
            return FailureResult(
                enterResult.ErrorCode ?? RewardCommandErrorCodes.EmptyCandidates,
                enterResult.ErrorMessage ?? "Failed to enter and lock reward offers.");
        }

        foreach (var entry in parsedEntries)
        {
            if (!entry.IsCardChoice || entry == primaryCardEntry || entry.Cards.Count == 0)
            {
                continue;
            }

            var subContextId = $"{normalizedContextId}::{entry.RewardType}";
            var subItems = BuildOfferItems(entry.RewardType, entry.Cards);
            entry.CardChoiceContextId = subContextId;
            entry.OfferItems = subItems;
            var subEnter = CommandService.EnterAndLockOffers(
                normalizedRunId,
                subContextId,
                subItems,
                provenance,
                normalizedEncounterType,
                effectiveIsBoss);
            if (!subEnter.IsSuccess)
            {
                return FailureResult(
                    subEnter.ErrorCode ?? RewardCommandErrorCodes.EmptyCandidates,
                    subEnter.ErrorMessage ?? $"Failed to lock secondary card offer '{entry.RewardType}'.");
            }
        }

        var session = new RewardSessionRecord
        {
            RunId = normalizedRunId,
            ContextId = normalizedContextId,
            NodeId = _runContext.NodeId,
            NodeType = string.IsNullOrEmpty(_runContext.NodeType) ? normalizedEncounterType : _runContext.NodeType,
            EncounterType = normalizedEncounterType,
            IsBossEncounter = effectiveIsBoss,
            FloorIndex = Math.Max(1, floorIndex),
            RewardPoolId = NormalizeText(rewardPoolId),
            Source = "shared-card-pool",
            PrimaryCardRewardType = primaryCardEntry?.RewardType ?? string.Empty,
            Provenance = provenance,
            PrimaryOfferItems = primaryItems,
            Entries = parsedEntries,
            LegacyOffers = parsedLegacyOffers,
        };
        _sessions[normalizedContextId] = session;

        // Legal ADR-0032 autosave boundary 1: initial OfferLockSnapshot lock on first display.
        var autosaveWriteOk = true;
        var lockAutosave = StateOwner.GetLatestAutosave(normalizedContextId);
        if (_autosavePersistenceEnabled
            && lockAutosave is not null
            && string.Equals(
                lockAutosave.SavePointId,
                $"{RewardProductionStateOwner.LockSavePointPrefix}{normalizedContextId}",
                StringComparison.Ordinal))
        {
            autosaveWriteOk = WriteBoundaryAutosaveToSlot(session, lockAutosave);
        }

        return new global::Godot.Collections.Dictionary
        {
            { "ok", true },
            { "is_reentry", false },
            { "context_id", normalizedContextId },
            { "autosave_write_ok", autosaveWriteOk },
            { "autosave_write_error", _lastAutosaveWriteError },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(normalizedContextId) },
        };
    }

    public global::Godot.Collections.Dictionary GetImmutableSceneSnapshot(string contextId)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary();
        }

        var coreSnapshot = CommandService.GetPresentationSnapshot(key);
        var activeCardEntry = FindFirstUnresolvedCardChoiceEntry(session);
        var activeCardSnap = activeCardEntry is not null && !string.IsNullOrEmpty(activeCardEntry.CardChoiceContextId)
            ? CommandService.GetPresentationSnapshot(activeCardEntry.CardChoiceContextId) ?? coreSnapshot
            : coreSnapshot;
        var unresolvedEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        var allEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var entry in session.Entries)
        {
            allEntries.Add(BuildGodotEntryDictionary(entry));
            if (entry.ResolutionState == EntryResolutionState.Unresolved)
            {
                unresolvedEntries.Add(BuildGodotEntryDictionary(entry));
            }
        }

        var lockedCardsSource = ResolveLockedDisplayCards(session);
        var offersArray = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var card in lockedCardsSource)
        {
            offersArray.Add(BuildGodotCardDictionary(card));
        }

        var displayOrder = new global::Godot.Collections.Array<string>();
        var stableIds = new global::Godot.Collections.Array<string>();
        if (activeCardSnap is not null)
        {
            foreach (var item in activeCardSnap.DisplayOrder)
            {
                displayOrder.Add(item);
            }

            foreach (var sid in activeCardSnap.StableIds)
            {
                stableIds.Add(sid);
            }
        }

        var allResolved = AreAllEntriesResolved(session);
        var isSettled = allResolved
            && coreSnapshot is not null
            && coreSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled;

        return new global::Godot.Collections.Dictionary
        {
            { "context_id", session.ContextId },
            { "act_id", 1 },
            { "encounter_type", session.EncounterType },
            { "is_boss_encounter", session.IsBossEncounter },
            { "floor", session.FloorIndex },
            { "reward_pool_id", session.RewardPoolId },
            { "source", session.Source },
            { "settlement_status", coreSnapshot?.SettlementStatus.ToString() ?? RewardSettlementStatus.Unsettled.ToString() },
            { "is_settled", isSettled },
            { "all_entries_resolved", allResolved },
            { "selected_index", activeCardSnap?.SelectedIndex ?? session.LastPreviewSelectedIndex ?? -1 },
            { "primary_card_reward_type", session.PrimaryCardRewardType },
            { "claim_writeback_count", session.ClaimWritebackCount },
            { "skip_writeback_count", session.SkipWritebackCount },
            { "committed_writeback_count", coreSnapshot?.CommittedWritebackCount ?? 0 },
            { "route_transition_count", coreSnapshot?.RouteTransitionCount ?? 0 },
            { "autosave_write_count", coreSnapshot?.AutosaveWriteCount ?? 0 },
            { "rng_stream", coreSnapshot?.Provenance.RngStream ?? session.Provenance.RngStream },
            { "stream_position", coreSnapshot?.Provenance.StreamPosition ?? session.Provenance.StreamPosition },
            { "display_order", displayOrder },
            { "stable_ids", stableIds },
            { "entries", unresolvedEntries },
            { "all_entries", allEntries },
            { "offers", offersArray },
        };
    }

    /// <summary>
    /// Returns a fresh deep-copied payload preserving the full initial locked offer view for
    /// legacy test compatibility without exposing any mutable internal collections.
    /// </summary>
    public global::Godot.Collections.Dictionary GetLockedOfferPayloadSnapshot(string contextId)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary();
        }

        var allEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var entry in session.Entries)
        {
            allEntries.Add(BuildGodotEntryDictionary(entry));
        }

        var legacyOffers = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var card in session.LegacyOffers)
        {
            legacyOffers.Add(BuildGodotCardDictionary(card));
        }

        return new global::Godot.Collections.Dictionary
        {
            { "context_id", session.ContextId },
            { "act_id", 1 },
            { "encounter_type", session.EncounterType },
            { "floor", session.FloorIndex },
            { "reward_pool_id", session.RewardPoolId },
            { "entries", allEntries },
            { "offers", legacyOffers },
            { "source", session.Source },
        };
    }

    public global::Godot.Collections.Dictionary PreviewSelection(string contextId, int candidateIndex)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "Reward session is already settled.");
        }

        var activeCardEntry = FindFirstUnresolvedCardChoiceEntry(session);
        if (activeCardEntry is null)
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "No unresolved card choice entry remains.");
        }

        if (candidateIndex < -1 || candidateIndex >= activeCardEntry.Cards.Count)
        {
            return FailureResult(
                RewardCommandErrorCodes.IndexOutOfRange,
                $"Preview index {candidateIndex} is out of valid range [0, {activeCardEntry.Cards.Count - 1}].");
        }

        var targetContextId = string.IsNullOrEmpty(activeCardEntry.CardChoiceContextId)
            ? session.ContextId
            : activeCardEntry.CardChoiceContextId;
        var previewSnapshot = CommandService.PreviewSelectionOrReturn(
            targetContextId,
            candidateIndex >= 0 ? candidateIndex : null);
        if (previewSnapshot is null)
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward offer context not found.");
        }

        if (previewSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled)
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "Card choice context is already settled.");
        }

        session.LastPreviewSelectedIndex = candidateIndex >= 0 ? candidateIndex : null;
        var selectedCardId = candidateIndex >= 0 ? activeCardEntry.Cards[candidateIndex].Id : string.Empty;
        var selectedCardName = candidateIndex >= 0 ? activeCardEntry.Cards[candidateIndex].DisplayName : string.Empty;

        return new global::Godot.Collections.Dictionary
        {
            { "ok", true },
            { "selected_index", candidateIndex },
            { "selected_card_id", selectedCardId },
            { "selected_card_name", selectedCardName },
            { "writeback_committed", false },
            { "route_transition_committed", false },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(key) },
        };
    }

    public global::Godot.Collections.Dictionary ConfirmCardEntry(
        string contextId,
        string rewardType,
        int candidateIndex,
        bool legacyAutoSkipRemainingEntries = false)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate confirm rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var targetEntry = ResolveCardEntry(session, rewardType);
        if (targetEntry is null)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Requested card choice reward entry is unavailable or already settled.",
                GetImmutableSceneSnapshot(key));
        }

        if (targetEntry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{targetEntry.RewardType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        if (targetEntry.Cards.Count == 0
            || (targetEntry != SelectPrimaryCardChoiceEntry(session.Entries)
                && string.IsNullOrEmpty(targetEntry.CardChoiceContextId)))
        {
            return FailureResult(
                RewardCommandErrorCodes.EmptyCandidates,
                "Card choice entry has no locked candidates.",
                GetImmutableSceneSnapshot(key));
        }

        var targetContextId = string.IsNullOrEmpty(targetEntry.CardChoiceContextId)
            ? session.ContextId
            : targetEntry.CardChoiceContextId;
        var cmdResult = CommandService.Confirm(
            targetContextId,
            candidateIndex >= 0 ? candidateIndex : null);
        if (!cmdResult.IsSuccess || !cmdResult.WritebackCommitted || cmdResult.Snapshot is null)
        {
            return FailureResult(
                cmdResult.ErrorCode ?? RewardCommandErrorCodes.MissingSelection,
                cmdResult.ErrorMessage ?? "Reward confirm rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var grantedCardId = cmdResult.Snapshot.SelectedCardId
            ?? (candidateIndex >= 0 && candidateIndex < cmdResult.Snapshot.Candidates.Count
                ? cmdResult.Snapshot.Candidates[candidateIndex].CardId
                : string.Empty);

        targetEntry.ResolutionState = EntryResolutionState.Claimed;
        session.ClaimWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;
        if (!string.IsNullOrWhiteSpace(grantedCardId))
        {
            _runContext.DeckCardIds.Add(grantedCardId.Trim());
        }

        if (legacyAutoSkipRemainingEntries)
        {
            MarkRemainingEntriesSkipped(session, -1);
        }

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "confirm",
            rewardType: targetEntry.RewardType,
            grantedCardId: grantedCardId,
            selectedIndex: candidateIndex,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary ClaimNonCardEntry(string contextId, string rewardType)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate claim rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var normalizedType = NormalizeText(rewardType);
        var entry = session.Entries.FirstOrDefault(
            e => string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
        if (entry is null || entry.IsCardChoice)
        {
            return FailureResult(
                RewardCommandErrorCodes.ContextNotFound,
                $"Non-card reward entry '{normalizedType}' was not found.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{normalizedType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        var goldDelta = 0;
        var consumableId = string.Empty;
        var relicId = string.Empty;

        if (string.Equals(normalizedType, "gold", StringComparison.Ordinal))
        {
            goldDelta = ReadConfigInt(entry.Config, "amount", 0);
        }
        else if (string.Equals(normalizedType, "consumable", StringComparison.Ordinal))
        {
            consumableId = ReadConfigString(entry.Config, "item_id");
        }
        else if (string.Equals(normalizedType, "relic", StringComparison.Ordinal))
        {
            relicId = ReadConfigString(entry.Config, "relic_id");
        }

        entry.ResolutionState = EntryResolutionState.Claimed;
        session.ClaimWritebackCount += 1;
        if (goldDelta > 0)
        {
            _runContext.Gold += goldDelta;
        }

        if (!string.IsNullOrWhiteSpace(consumableId))
        {
            _runContext.ConsumableIds.Add(consumableId.Trim());
        }

        if (!string.IsNullOrWhiteSpace(relicId) && !_runContext.RelicIds.Contains(relicId.Trim()))
        {
            _runContext.RelicIds.Add(relicId.Trim());
        }

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "confirm",
            rewardType: normalizedType,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: goldDelta,
            consumableId: consumableId,
            relicId: relicId,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary SkipRewardEntry(
        string contextId,
        string rewardType,
        int priorHighlightedIndex = -1)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate skip rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var normalizedType = NormalizeText(rewardType);
        RewardEntryRecord? entry = string.IsNullOrEmpty(normalizedType)
            ? FindFirstUnresolvedCardChoiceEntry(session)
            : session.Entries.FirstOrDefault(e => string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
        if (entry is null)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "No matching unresolved reward entry exists to skip.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{entry.RewardType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.IsCardChoice && !string.IsNullOrEmpty(entry.CardChoiceContextId))
        {
            var cmdRes = CommandService.Skip(
                entry.CardChoiceContextId,
                priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
            if (!cmdRes.IsSuccess)
            {
                return FailureResult(
                    cmdRes.ErrorCode ?? RewardCommandErrorCodes.AlreadySettled,
                    cmdRes.ErrorMessage ?? "Reward skip rejected.",
                    GetImmutableSceneSnapshot(key));
            }
        }

        entry.ResolutionState = EntryResolutionState.Skipped;
        session.SkipWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "skip",
            rewardType: entry.RewardType,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary SkipAllRemainingEntries(
        string contextId,
        int priorHighlightedIndex = -1)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate skip-all rejected.",
                GetImmutableSceneSnapshot(key));
        }

        MarkRemainingEntriesSkipped(session, priorHighlightedIndex);

        var primarySnap = CommandService.GetPresentationSnapshot(session.ContextId);
        if (primarySnap is not null && primarySnap.SettlementStatus == RewardSettlementStatus.Unsettled)
        {
            var skipRes = CommandService.Skip(
                session.ContextId,
                priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
            if (!skipRes.IsSuccess)
            {
                return FailureResult(
                    skipRes.ErrorCode ?? RewardCommandErrorCodes.AlreadySettled,
                    skipRes.ErrorMessage ?? "Failed to skip reward session.",
                    GetImmutableSceneSnapshot(key));
            }
        }

        session.SkipWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "skip_all",
            rewardType: string.Empty,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary RequestRouteReturn(string contextId, bool uncommittedPreview)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary
            {
                { "ok", false },
                { "writeback_committed", false },
                { "transition_committed", false },
                { "route_transition_committed", false },
                { "already_transitioned", false },
                { "is_uncommitted_preview", uncommittedPreview },
                { "total_transitions", 0 },
                { "next_route", RewardRouteOwnershipService.RewardRoute },
                { "scene_path", RewardScenePath },
                { "error_code", RewardCommandErrorCodes.ContextNotFound },
                { "error_message", "Reward context does not exist." },
            };
        }

        if (!AreAllEntriesResolved(session))
        {
            if (uncommittedPreview)
            {
                return new global::Godot.Collections.Dictionary
                {
                    { "ok", true },
                    { "is_uncommitted_preview", true },
                    { "transition_committed", false },
                    { "route_transition_committed", false },
                    { "writeback_committed", false },
                    { "already_transitioned", false },
                    { "total_transitions", 0 },
                    { "next_route", RewardRouteOwnershipService.RewardRoute },
                    { "scene_path", RewardScenePath },
                    { "is_boss_encounter", session.IsBossEncounter },
                    { "error_code", string.Empty },
                    { "error_message", string.Empty },
                    { "snapshot", GetImmutableSceneSnapshot(key) },
                };
            }

            return new global::Godot.Collections.Dictionary
            {
                { "ok", false },
                { "is_uncommitted_preview", false },
                { "transition_committed", false },
                { "route_transition_committed", false },
                { "writeback_committed", false },
                { "already_transitioned", false },
                { "total_transitions", 0 },
                { "next_route", RewardRouteOwnershipService.RewardRoute },
                { "scene_path", RewardScenePath },
                { "is_boss_encounter", session.IsBossEncounter },
                { "error_code", RewardCommandErrorCodes.UnsettledRouteTransitionBlocked },
                { "error_message", "Cannot leave Reward while unresolved reward entries remain." },
                { "snapshot", GetImmutableSceneSnapshot(key) },
            };
        }

        var result = CommandService.ResolveRouteReturn(session.ContextId, uncommittedPreview);
        return new global::Godot.Collections.Dictionary
        {
            { "ok", result.IsSuccess },
            { "writeback_committed", false },
            { "transition_committed", result.TransitionCommitted },
            { "route_transition_committed", result.TransitionCommitted },
            { "already_transitioned", result.AlreadyTransitioned },
            { "is_uncommitted_preview", result.IsUncommittedPreview },
            { "total_transitions", result.TotalTransitions },
            { "next_route", result.NextRoute },
            { "scene_path", MapRouteToScenePath(result.NextRoute) },
            { "is_boss_encounter", session.IsBossEncounter },
            { "error_code", result.ErrorCode ?? string.Empty },
            { "error_message", result.ErrorMessage ?? string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(key) },
        };
    }

    private void MarkRemainingEntriesSkipped(RewardSessionRecord session, int priorHighlightedIndex)
    {
        foreach (var entry in session.Entries)
        {
            if (entry.ResolutionState != EntryResolutionState.Unresolved)
            {
                continue;
            }

            if (entry.IsCardChoice && !string.IsNullOrEmpty(entry.CardChoiceContextId))
            {
                var subSnap = CommandService.GetPresentationSnapshot(entry.CardChoiceContextId);
                if (subSnap is not null && subSnap.SettlementStatus == RewardSettlementStatus.Unsettled)
                {
                    CommandService.Skip(
                        entry.CardChoiceContextId,
                        priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
                }
            }

            entry.ResolutionState = EntryResolutionState.Skipped;
        }
    }

    private (bool TransitionCommitted, string NextRoute, string ScenePath, int TotalTransitions) FinalizeRouteIfAllEntriesResolved(
        RewardSessionRecord session)
    {
        if (!AreAllEntriesResolved(session))
        {
            var currentSnap = CommandService.GetPresentationSnapshot(session.ContextId);
            return (false, RewardRouteOwnershipService.RewardRoute, RewardScenePath, currentSnap?.RouteTransitionCount ?? 0);
        }

        var primarySnap = CommandService.GetPresentationSnapshot(session.ContextId);
        if (primarySnap is not null && primarySnap.SettlementStatus == RewardSettlementStatus.Unsettled)
        {
            CommandService.Skip(session.ContextId);
        }

        var routeRes = CommandService.ResolveRouteReturn(session.ContextId, uncommittedPreview: false);
        var scenePath = MapRouteToScenePath(routeRes.NextRoute);

        if (routeRes.TransitionCommitted && !session.SettledAutosaveWritten)
        {
            _runContext.CompletedNodes += 1;
            if (!string.IsNullOrWhiteSpace(session.NodeId))
            {
                _runContext.CompletedNodeIds.Add(session.NodeId);
            }

            session.SettledAutosaveWritten = true;
            // Legal ADR-0032 autosave boundary 2: single settled writeback once all entries resolve.
            var settledAutosave = StateOwner.GetLatestAutosave(session.ContextId);
            if (_autosavePersistenceEnabled
                && settledAutosave is not null
                && string.Equals(
                    settledAutosave.SavePointId,
                    $"{RewardProductionStateOwner.SettledSavePointPrefix}{session.ContextId}",
                    StringComparison.Ordinal))
            {
                WriteBoundaryAutosaveToSlot(session, settledAutosave);
            }
        }

        return (routeRes.TransitionCommitted, routeRes.NextRoute, scenePath, routeRes.TotalTransitions);
    }

    private global::Godot.Collections.Dictionary BuildOutcomeDictionary(
        bool ok,
        string action,
        string rewardType,
        string grantedCardId,
        int selectedIndex,
        int goldDelta,
        string consumableId,
        string relicId,
        bool writebackCommitted,
        (bool TransitionCommitted, string NextRoute, string ScenePath, int TotalTransitions) routeOutcome,
        RewardSessionRecord session)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "ok", ok },
            { "action", action },
            { "context_id", session.ContextId },
            { "reward_type", rewardType },
            { "granted_card_id", grantedCardId },
            { "selected_index", selectedIndex },
            { "gold_delta", goldDelta },
            { "consumable_id", consumableId },
            { "relic_id", relicId },
            { "writeback_committed", writebackCommitted },
            { "route_transition_committed", routeOutcome.TransitionCommitted },
            { "next_route", routeOutcome.NextRoute },
            { "scene_path", routeOutcome.ScenePath },
            { "is_boss_encounter", session.IsBossEncounter },
            { "all_entries_resolved", AreAllEntriesResolved(session) },
            { "claim_writeback_count", session.ClaimWritebackCount },
            { "skip_writeback_count", session.SkipWritebackCount },
            { "route_transition_count", routeOutcome.TotalTransitions },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(session.ContextId) },
        };
    }

    private static global::Godot.Collections.Dictionary FailureResult(
        string errorCode,
        string errorMessage,
        global::Godot.Collections.Dictionary? snapshot = null)
    {
        var dict = new global::Godot.Collections.Dictionary
        {
            { "ok", false },
            { "error_code", errorCode },
            { "error_message", errorMessage },
            { "writeback_committed", false },
            { "route_transition_committed", false },
            { "granted_card_id", string.Empty },
            { "gold_delta", 0 },
            { "consumable_id", string.Empty },
            { "relic_id", string.Empty },
            { "next_route", RewardRouteOwnershipService.RewardRoute },
            { "scene_path", RewardScenePath },
        };
        if (snapshot is not null)
        {
            dict["snapshot"] = snapshot;
        }

        return dict;
    }

    private static string MapRouteToScenePath(string nextRoute)
    {
        if (string.Equals(nextRoute, RewardProductionStateOwner.BossSettlementRoute, StringComparison.Ordinal))
        {
            return SettlementScenePath;
        }

        if (string.Equals(nextRoute, RewardRouteOwnershipService.MapRoute, StringComparison.Ordinal))
        {
            return MapScenePath;
        }

        return RewardScenePath;
    }

    private static bool AreAllEntriesResolved(RewardSessionRecord session)
    {
        if (session.Entries.Count == 0)
        {
            return true;
        }

        return session.Entries.All(static e => e.ResolutionState != EntryResolutionState.Unresolved);
    }

    private static RewardEntryRecord? SelectPrimaryCardChoiceEntry(List<RewardEntryRecord> entries)
    {
        RewardEntryRecord? fallback = null;
        foreach (var entry in entries)
        {
            if (!entry.IsCardChoice)
            {
                continue;
            }

            if (entry.Cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static RewardEntryRecord? FindFirstUnresolvedCardChoiceEntry(RewardSessionRecord session)
    {
        RewardEntryRecord? fallback = null;
        foreach (var entry in session.Entries)
        {
            if (!entry.IsCardChoice || entry.ResolutionState != EntryResolutionState.Unresolved)
            {
                continue;
            }

            if (entry.Cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static RewardEntryRecord? ResolveCardEntry(RewardSessionRecord session, string rewardType)
    {
        var normalizedType = NormalizeText(rewardType);
        if (string.IsNullOrEmpty(normalizedType))
        {
            return FindFirstUnresolvedCardChoiceEntry(session);
        }

        return session.Entries.FirstOrDefault(
            e => e.IsCardChoice && string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
    }

    private static List<RewardCardRecord> ResolveLockedDisplayCards(RewardSessionRecord session)
    {
        var firstUnresolved = FindFirstUnresolvedCardChoiceEntry(session);
        if (firstUnresolved is not null)
        {
            return firstUnresolved.Cards;
        }

        return new List<RewardCardRecord>();
    }

    private static OfferItem[] BuildOfferItems(string prefix, List<RewardCardRecord> cards)
    {
        var items = new OfferItem[cards.Count];
        for (var i = 0; i < cards.Count; i++)
        {
            var card = cards[i];
            var cardId = string.IsNullOrWhiteSpace(card.Id) ? $"card.unknown.{i}" : card.Id;
            items[i] = new OfferItem(
                OfferItemId: $"{prefix}:{i}:{cardId}",
                CardId: cardId,
                Form: ParseCardForm(card.Form),
                Route: null,
                Rarity: string.IsNullOrWhiteSpace(card.Rarity) ? "Common" : card.Rarity);
        }

        return items;
    }

    private static CardForm ParseCardForm(string rawForm)
    {
        if (Enum.TryParse<CardForm>(rawForm, ignoreCase: true, out var parsed)
            && Enum.IsDefined(typeof(CardForm), parsed))
        {
            return parsed;
        }

        return CardForm.Base;
    }

    private static string NormalizeEncounterType(string encounterType, bool isBossEncounter)
    {
        if (isBossEncounter)
        {
            return "boss";
        }

        var normalized = NormalizeText(encounterType).ToLowerInvariant();
        return normalized switch
        {
            "combat" => "normal",
            "normal" => "normal",
            "elite" => "elite",
            "boss" => "boss",
            "event" => "event",
            _ => "normal",
        };
    }

    private static long ComputeDeterministicStreamPosition(string contextId)
    {
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(contextId));
        var value = BitConverter.ToUInt32(hash, 0) & 0x7FFFFFFFu;
        return value;
    }

    private static List<RewardEntryRecord> ParseEntries(global::Godot.Collections.Array? source)
    {
        var list = new List<RewardEntryRecord>();
        if (source is null)
        {
            return list;
        }

        foreach (var item in source)
        {
            if (item.VariantType != Variant.Type.Dictionary)
            {
                continue;
            }

            var dict = item.AsGodotDictionary();
            var rewardType = ReadDictString(dict, "reward_type");
            if (string.IsNullOrEmpty(rewardType))
            {
                continue;
            }

            var entryId = ReadDictString(dict, "entry_id");
            if (string.IsNullOrEmpty(entryId))
            {
                entryId = rewardType;
            }

            var config = ReadPlainConfig(dict, "config");
            var cards = ReadCardsFromEntry(dict);

            list.Add(new RewardEntryRecord
            {
                EntryId = entryId,
                RewardType = rewardType,
                Title = ReadDictString(dict, "title"),
                Tooltip = ReadDictString(dict, "tooltip"),
                IconPath = ReadDictString(dict, "icon_path"),
                Config = config,
                Cards = cards,
            });
        }

        return list;
    }

    private static List<RewardCardRecord> ReadCardsFromEntry(global::Godot.Collections.Dictionary entry)
    {
        if (!entry.ContainsKey("cards"))
        {
            return new List<RewardCardRecord>();
        }

        var cardsVar = entry["cards"];
        if (cardsVar.VariantType != Variant.Type.Array)
        {
            return new List<RewardCardRecord>();
        }

        return ParseCards(cardsVar.AsGodotArray());
    }

    private static List<RewardCardRecord> ParseCards(global::Godot.Collections.Array? source)
    {
        var list = new List<RewardCardRecord>();
        if (source is null)
        {
            return list;
        }

        var idx = 0;
        foreach (var item in source)
        {
            if (item.VariantType != Variant.Type.Dictionary)
            {
                continue;
            }

            idx++;
            list.Add(ParseSingleCard(item.AsGodotDictionary(), idx));
        }

        return list;
    }

    private static RewardCardRecord ParseSingleCard(global::Godot.Collections.Dictionary dict, int defaultIndex)
    {
        var id = ReadDictString(dict, "id");
        var name = ReadDictString(dict, "name");
        var description = ReadDictString(dict, "description");
        var displayName = ReadDictString(dict, "display_name");
        if (string.IsNullOrEmpty(displayName))
        {
            displayName = name;
        }

        var displayDescription = ReadDictString(dict, "display_description");
        if (string.IsNullOrEmpty(displayDescription))
        {
            displayDescription = description;
        }

        var offerIndex = ReadDictInt(dict, "offer_index", defaultIndex);
        return new RewardCardRecord
        {
            Id = id,
            NameKey = ReadDictString(dict, "name_key", $"{id}.name"),
            DescriptionKey = ReadDictString(dict, "description_key", $"{id}.description"),
            Name = name,
            Description = description,
            DisplayName = displayName,
            DisplayDescription = displayDescription,
            ArtPath = ReadDictString(dict, "art_path"),
            Form = ReadDictString(dict, "form", "Base"),
            Rarity = ReadDictString(dict, "rarity", "Common"),
            Selectable = ReadDictBool(dict, "selectable", true),
            Source = ReadDictString(dict, "source", "shared-card-pool"),
            OfferIndex = offerIndex,
        };
    }

    private static global::Godot.Collections.Dictionary BuildGodotEntryDictionary(RewardEntryRecord entry)
    {
        var configDict = new global::Godot.Collections.Dictionary();
        foreach (var pair in entry.Config)
        {
            configDict[pair.Key] = ConvertObjectToVariant(pair.Value);
        }

        var dict = new global::Godot.Collections.Dictionary
        {
            { "entry_id", entry.EntryId },
            { "reward_type", entry.RewardType },
            { "title", entry.Title },
            { "tooltip", entry.Tooltip },
            { "icon_path", entry.IconPath },
            { "config", configDict },
        };

        if (entry.IsCardChoice)
        {
            var cardsArr = new global::Godot.Collections.Array();
            foreach (var card in entry.Cards)
            {
                cardsArr.Add(BuildGodotCardDictionary(card));
            }

            dict["cards"] = cardsArr;
        }

        return dict;
    }

    private static global::Godot.Collections.Dictionary BuildGodotCardDictionary(RewardCardRecord card)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "id", card.Id },
            { "name_key", card.NameKey },
            { "description_key", card.DescriptionKey },
            { "name", card.Name },
            { "description", card.Description },
            { "display_name", card.DisplayName },
            { "display_description", card.DisplayDescription },
            { "art_path", card.ArtPath },
            { "form", card.Form },
            { "selectable", card.Selectable },
            { "source", card.Source },
            { "offer_index", card.OfferIndex },
        };
    }

    private static Dictionary<string, object?> ReadPlainConfig(global::Godot.Collections.Dictionary source, string key)
    {
        var result = new Dictionary<string, object?>(StringComparer.Ordinal);
        if (!source.ContainsKey(key))
        {
            return result;
        }

        var val = source[key];
        if (val.VariantType != Variant.Type.Dictionary)
        {
            return result;
        }

        var dict = val.AsGodotDictionary();
        foreach (var pair in dict)
        {
            result[pair.Key.ToString()] = ConvertVariantToPlainObject(pair.Value);
        }

        return result;
    }

    private static object? ConvertVariantToPlainObject(Variant variant)
    {
        return variant.VariantType switch
        {
            Variant.Type.Nil => null,
            Variant.Type.Bool => variant.AsBool(),
            Variant.Type.Int => variant.AsInt64(),
            Variant.Type.Float => variant.AsDouble(),
            Variant.Type.String => variant.AsString(),
            _ => variant.ToString(),
        };
    }

    private static Variant ConvertObjectToVariant(object? value)
    {
        return value switch
        {
            null => default,
            string text => Variant.CreateFrom(text),
            bool flag => Variant.CreateFrom(flag),
            int number => Variant.CreateFrom(number),
            long number => Variant.CreateFrom(number),
            float number => Variant.CreateFrom(number),
            double number => Variant.CreateFrom(number),
            _ => Variant.CreateFrom(value.ToString() ?? string.Empty),
        };
    }

    private static string ReadDictString(global::Godot.Collections.Dictionary dict, string key, string fallback = "")
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        if (v.VariantType == Variant.Type.Nil)
        {
            return fallback;
        }

        var text = v.ToString().Trim();
        return string.IsNullOrEmpty(text) ? fallback : text;
    }

    private static int ReadDictInt(global::Godot.Collections.Dictionary dict, string key, int fallback)
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        return v.VariantType switch
        {
            Variant.Type.Int => (int)v.AsInt64(),
            Variant.Type.Float => (int)v.AsDouble(),
            Variant.Type.String => int.TryParse(v.AsString(), out var parsed) ? parsed : fallback,
            _ => fallback,
        };
    }

    private static bool ReadDictBool(global::Godot.Collections.Dictionary dict, string key, bool fallback)
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        return v.VariantType == Variant.Type.Bool ? v.AsBool() : fallback;
    }

    private static int ReadConfigInt(Dictionary<string, object?> config, string key, int fallback)
    {
        if (!config.TryGetValue(key, out var raw) || raw is null)
        {
            return fallback;
        }

        return raw switch
        {
            int n => n,
            long l => (int)l,
            double d => (int)d,
            string s => int.TryParse(s, out var parsed) ? parsed : fallback,
            _ => fallback,
        };
    }

    private static string ReadConfigString(Dictionary<string, object?> config, string key)
    {
        if (!config.TryGetValue(key, out var raw) || raw is null)
        {
            return string.Empty;
        }

        return Convert.ToString(raw)?.Trim() ?? string.Empty;
    }

    private static string NormalizeText(string? value)
    {
        return string.IsNullOrWhiteSpace(value) ? string.Empty : value.Trim();
    }

    public static bool IsGovernedRewardSavePoint(string? savePointId)
    {
        if (string.IsNullOrWhiteSpace(savePointId))
        {
            return false;
        }

        var trimmed = savePointId.Trim();
        return trimmed.StartsWith(RewardProductionStateOwner.LockSavePointPrefix, StringComparison.Ordinal)
            || trimmed.StartsWith(RewardProductionStateOwner.SettledSavePointPrefix, StringComparison.Ordinal);
    }

    public static RewardEnvelopeValidationOutcome ValidateRewardEnvelopeRoot(
        JsonElement root,
        RewardProductionCommandService? targetCommandService = null)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward autosave JSON root must be an object.");
        }

        if (!TryReadJsonString(root, "run_id", out var runId)
            || !TryReadJsonString(root, "save_point_id", out var savePointId)
            || !TryReadJsonString(root, "schema_version", out var outerSchemaVersion)
            || !TryReadJsonString(root, "state_json", out var stateJson)
            || !TryReadJsonString(root, "integrity_hash", out var integrityHash)
            || !TryReadJsonDateTimeOffset(root, "saved_at", out var savedAt))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward autosave envelope is missing required metadata fields.");
        }

        if (!IsSupportedOuterSchemaVersion(outerSchemaVersion))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.VersionIncompatible,
                "migration_failed",
                $"Unsupported autosave envelope schema_version '{outerSchemaVersion}'.");
        }

        var expectedStateHash = ComputeSha256Hex(stateJson);
        if (!string.Equals(integrityHash, expectedStateHash, StringComparison.Ordinal))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward autosave state_json integrity hash mismatch.");
        }

        if (!IsGovernedRewardSavePoint(savePointId))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                "unsupported_resume_target",
                $"Save point '{savePointId}' is not a governed ADR-0032 reward boundary.");
        }

        if (!TryReadJsonString(root, "reward_schema_version", out var rewardSchemaVersion))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward autosave envelope is missing reward_schema_version.");
        }

        if (!string.Equals(rewardSchemaVersion, RewardProductionStateOwner.StateSchemaVersion, StringComparison.Ordinal))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.VersionIncompatible,
                "migration_failed",
                $"Unsupported reward save schema version '{rewardSchemaVersion}'. Expected '{RewardProductionStateOwner.StateSchemaVersion}'.");
        }

        if (!TryReadJsonString(root, "session_context_json", out var sessionContextJson)
            || !TryReadJsonString(root, "session_integrity_hash", out var sessionIntegrityHash))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward autosave envelope is missing required session_context_json or session_integrity_hash.");
        }

        if (!string.Equals(sessionIntegrityHash, ComputeSha256Hex(sessionContextJson), StringComparison.Ordinal))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward session context integrity check failed.");
        }

        RewardSessionContextEnvelope? sessionContext;
        try
        {
            sessionContext = JsonSerializer.Deserialize<RewardSessionContextEnvelope>(
                sessionContextJson,
                EnvelopeSerializerOptions);
        }
        catch (JsonException)
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward session context JSON is corrupt.");
        }

        if (sessionContext is null)
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                "Reward session context decoded to null.");
        }

        var expectedContextId = ExtractContextIdFromSavePoint(savePointId);
        if (string.IsNullOrWhiteSpace(sessionContext.ContextId)
            || !string.Equals(sessionContext.ContextId, sessionContext.ContextId.Trim(), StringComparison.Ordinal)
            || !string.Equals(sessionContext.ContextId, expectedContextId, StringComparison.Ordinal))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                "Reward session context id is missing, untrimmed, or does not match save_point_id.");
        }

        var validator = targetCommandService ?? new RewardProductionCommandService();
        var primaryValidation = validator.ValidateAndRestoreContinue(
            new AutosaveSnapshot(
                RunId: runId,
                SavePointId: savePointId,
                SchemaVersion: rewardSchemaVersion,
                StateJson: stateJson,
                SavedAt: savedAt));
        if (!primaryValidation.ContinueAllowed || primaryValidation.RestoredSnapshot is null)
        {
            var mappedErrorCode = MapContinueFailureErrorCode(
                primaryValidation.FailureCategory,
                primaryValidation.ErrorCode);
            return new RewardEnvelopeValidationOutcome
            {
                LoadValidation = new ContinueLoadValidationResult(
                    ContinueAllowed: false,
                    ErrorCode: mappedErrorCode,
                    ErrorMessage: primaryValidation.ErrorMessage ?? "Reward autosave validation failed."),
                FailureCategory = primaryValidation.FailureCategory,
                RecoveryOptions = primaryValidation.RecoveryOptions.Count > 0
                    ? primaryValidation.RecoveryOptions
                    : BlockedRecoveryOptions,
                CoreValidation = primaryValidation,
                SessionContext = null,
                SavePointId = savePointId,
                RunId = runId,
            };
        }

        var restoredSnapshot = primaryValidation.RestoredSnapshot;
        if (!string.Equals(sessionContext.ContextId, restoredSnapshot.OfferContextId, StringComparison.Ordinal))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                "Reward session context id does not match restored snapshot offerContextId.");
        }

        if (!ValidatePersistedRunState(sessionContext.RunState, out var runStateError))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                runStateError);
        }

        if (sessionContext.SecondaryCardAutosaves is null)
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                "Reward session secondary card autosave collection must not be null.");
        }

        var secondarySnapshotsByContextId = new Dictionary<string, RewardPresentationSnapshot>(StringComparer.Ordinal);
        foreach (var secondary in sessionContext.SecondaryCardAutosaves)
        {
            if (secondary is null)
            {
                return BlockedOutcome(
                    RewardContinueFailureCategory.ValidationFailed,
                    RewardCommandErrorCodes.ValidationFailedSave,
                    "Secondary reward autosave entry must not be null.");
            }

            var subResult = validator.ValidateAndRestoreContinue(
                new AutosaveSnapshot(
                    RunId: secondary.RunId,
                    SavePointId: secondary.SavePointId,
                    SchemaVersion: secondary.SchemaVersion,
                    StateJson: secondary.StateJson,
                    SavedAt: secondary.SavedAt));
            if (!subResult.ContinueAllowed || subResult.RestoredSnapshot is null)
            {
                var mappedSubCode = MapContinueFailureErrorCode(subResult.FailureCategory, subResult.ErrorCode);
                return new RewardEnvelopeValidationOutcome
                {
                    LoadValidation = new ContinueLoadValidationResult(
                        ContinueAllowed: false,
                        ErrorCode: mappedSubCode,
                        ErrorMessage: subResult.ErrorMessage ?? "Secondary reward offer validation failed."),
                    FailureCategory = subResult.FailureCategory,
                    RecoveryOptions = subResult.RecoveryOptions.Count > 0
                        ? subResult.RecoveryOptions
                        : BlockedRecoveryOptions,
                    CoreValidation = subResult,
                    SessionContext = null,
                    SavePointId = savePointId,
                    RunId = runId,
                };
            }

            var subSnap = subResult.RestoredSnapshot;
            if (!string.Equals(subSnap.RunId, restoredSnapshot.RunId, StringComparison.Ordinal))
            {
                return BlockedOutcome(
                    RewardContinueFailureCategory.ValidationFailed,
                    RewardCommandErrorCodes.ValidationFailedSave,
                    "Secondary reward autosave RunId does not match primary RunId.");
            }

            if (!secondarySnapshotsByContextId.TryAdd(subSnap.OfferContextId, subSnap))
            {
                return BlockedOutcome(
                    RewardContinueFailureCategory.ValidationFailed,
                    RewardCommandErrorCodes.ValidationFailedSave,
                    $"Duplicate secondary reward autosave for context '{subSnap.OfferContextId}'.");
            }
        }

        if (!ValidateSessionEntriesAgainstSnapshot(
                sessionContext,
                restoredSnapshot,
                secondarySnapshotsByContextId,
                out var entryCrossCheckError))
        {
            return BlockedOutcome(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                entryCrossCheckError);
        }

        return new RewardEnvelopeValidationOutcome
        {
            LoadValidation = new ContinueLoadValidationResult(true, null, null),
            FailureCategory = RewardContinueFailureCategory.None,
            RecoveryOptions = Array.Empty<string>(),
            CoreValidation = primaryValidation,
            SessionContext = sessionContext,
            SavePointId = savePointId,
            RunId = runId,
        };
    }

    public global::Godot.Collections.Dictionary EvaluateContinueEnvelopeJson(string rawEnvelopeJson)
    {
        if (string.IsNullOrWhiteSpace(rawEnvelopeJson))
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "missing_save",
                "Continue is unavailable because no save payload was provided.");
        }

        try
        {
            using var doc = JsonDocument.Parse(rawEnvelopeJson.Trim(), EnvelopeParseOptions);
            var outcome = ValidateRewardEnvelopeRoot(doc.RootElement);
            if (!outcome.LoadValidation.ContinueAllowed
                || outcome.CoreValidation?.RestoredSnapshot is null
                || outcome.SessionContext is null
                || outcome.SessionContext.RunState is null)
            {
                return BuildBlockedContinueDictionary(
                    outcome.FailureCategory,
                    outcome.LoadValidation.ErrorCode ?? "invalid_integrity",
                    outcome.LoadValidation.ErrorMessage ?? "Continue blocked.");
            }

            var snap = outcome.CoreValidation.RestoredSnapshot;
            return new global::Godot.Collections.Dictionary
            {
                { "ok", true },
                { "category", RewardContinueFailureCategory.None.ToString() },
                { "error_code", string.Empty },
                { "error_message", string.Empty },
                { "recovery_options", new global::Godot.Collections.Array<string>() },
                { "run_id", snap.RunId },
                { "context_id", snap.OfferContextId },
                { "save_point_id", outcome.SavePointId },
                { "settlement_status", snap.SettlementStatus.ToString() },
                { "is_boss_encounter", snap.IsBossEncounter },
            };
        }
        catch (JsonException ex)
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                $"Reward autosave JSON is corrupt: {ex.Message}");
        }
    }

    public global::Godot.Collections.Dictionary RestoreContinueFromSlot(string slotPath = "")
    {
        var effectivePath = string.IsNullOrWhiteSpace(slotPath) ? _autosavePath : slotPath.Trim();
        var absPath = ResolveAbsoluteFilePath(effectivePath);
        if (!File.Exists(absPath))
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "missing_save",
                "Continue is unavailable because no save was found.");
        }

        string rawText;
        try
        {
            rawText = File.ReadAllText(absPath, Encoding.UTF8).Trim();
        }
        catch (Exception ex)
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                $"Failed to read reward autosave: {ex.Message}");
        }

        if (string.IsNullOrWhiteSpace(rawText))
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "missing_save",
                "Continue is unavailable because the autosave file is empty.");
        }

        try
        {
            using var doc = JsonDocument.Parse(rawText, EnvelopeParseOptions);
            var stagingOwner = new RewardProductionStateOwner();
            var stagingService = new RewardProductionCommandService(stagingOwner);
            var outcome = ValidateRewardEnvelopeRoot(doc.RootElement, stagingService);
            if (!outcome.LoadValidation.ContinueAllowed
                || outcome.CoreValidation?.RestoredSnapshot is null
                || outcome.SessionContext is null
                || outcome.SessionContext.RunState is null)
            {
                return BuildBlockedContinueDictionary(
                    outcome.FailureCategory,
                    outcome.LoadValidation.ErrorCode ?? "invalid_integrity",
                    outcome.LoadValidation.ErrorMessage ?? "Reward autosave validation failed.");
            }

            var restoredSnapshot = outcome.CoreValidation.RestoredSnapshot;
            if (restoredSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled
                && restoredSnapshot.RouteTransitionCount == 0)
            {
                stagingService.ResolveRouteReturn(restoredSnapshot.OfferContextId, uncommittedPreview: false);
                restoredSnapshot = stagingService.GetPresentationSnapshot(restoredSnapshot.OfferContextId)
                    ?? restoredSnapshot;
            }

            var session = BuildRestoredSessionRecord(restoredSnapshot, outcome.SessionContext);

            StateOwner = stagingOwner;
            CommandService = stagingService;
            _sessions.Clear();
            _sessions[session.ContextId] = session;
            _runContext = BuildRestoredRunContext(session, outcome.SessionContext.RunState);
            _lastAutosaveWriteError = string.Empty;
            _lastWrittenSavePointId = outcome.SavePointId;

            var nextRoute = restoredSnapshot.SettlementStatus == RewardSettlementStatus.Unsettled
                ? RewardRouteOwnershipService.RewardRoute
                : (restoredSnapshot.ResolvedNextRoute
                    ?? (restoredSnapshot.IsBossEncounter
                        ? RewardProductionStateOwner.BossSettlementRoute
                        : RewardRouteOwnershipService.MapRoute));

            return new global::Godot.Collections.Dictionary
            {
                { "ok", true },
                { "category", RewardContinueFailureCategory.None.ToString() },
                { "error_code", string.Empty },
                { "error_message", string.Empty },
                { "recovery_options", new global::Godot.Collections.Array<string>() },
                { "run_id", restoredSnapshot.RunId },
                { "context_id", restoredSnapshot.OfferContextId },
                { "save_point_id", outcome.SavePointId },
                { "settlement_status", restoredSnapshot.SettlementStatus.ToString() },
                { "is_boss_encounter", restoredSnapshot.IsBossEncounter },
                { "next_route", nextRoute },
                { "scene_path", MapRouteToScenePath(nextRoute) },
                { "node_id", session.NodeId },
                { "node_type", session.NodeType },
                { "floor", session.FloorIndex },
                { "run_state", BuildGodotRunStateDictionary(_runContext) },
                { "snapshot", GetImmutableSceneSnapshot(session.ContextId) },
            };
        }
        catch (JsonException ex)
        {
            return BuildBlockedContinueDictionary(
                RewardContinueFailureCategory.Corrupt,
                "invalid_integrity",
                $"Reward autosave JSON is corrupt: {ex.Message}");
        }
    }

    public bool WriteBoundaryAutosaveToSlot(string contextId)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            _lastAutosaveWriteError = "reward_context_not_found";
            return false;
        }

        var latest = StateOwner.GetLatestAutosave(key);
        if (latest is null)
        {
            _lastAutosaveWriteError = "autosave_snapshot_not_found";
            return false;
        }

        return WriteBoundaryAutosaveToSlot(session, latest);
    }

    private bool WriteBoundaryAutosaveToSlot(RewardSessionRecord session, AutosaveSnapshot autosave)
    {
        if (autosave.SavePointId.StartsWith(RewardProductionStateOwner.SettledSavePointPrefix, StringComparison.Ordinal)
            && !AreAllEntriesResolved(session))
        {
            _lastAutosaveWriteError = "partial_entries_unresolved";
            return false;
        }

        var targetPath = ResolveAbsoluteFilePath(_autosavePath);
        var tmpPath = targetPath + ".tmp";
        try
        {
            var directory = Path.GetDirectoryName(targetPath);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }

            var sessionContextEnvelope = BuildSessionContextEnvelope(session);
            var sessionContextJson = JsonSerializer.Serialize(sessionContextEnvelope, EnvelopeSerializerOptions);
            var sessionIntegrityHash = ComputeSha256Hex(sessionContextJson);
            var stateIntegrityHash = ComputeSha256Hex(autosave.StateJson);

            var envelope = new Dictionary<string, object?>
            {
                ["run_id"] = autosave.RunId,
                ["save_point_id"] = autosave.SavePointId,
                ["schema_version"] = EnvelopeSchemaVersion,
                ["reward_schema_version"] = autosave.SchemaVersion,
                ["saved_at"] = autosave.SavedAt.ToString("O"),
                ["state_json"] = autosave.StateJson,
                ["integrity_hash"] = stateIntegrityHash,
                ["session_context_json"] = sessionContextJson,
                ["session_integrity_hash"] = sessionIntegrityHash,
            };

            var serialized = JsonSerializer.Serialize(envelope, EnvelopeSerializerOptions);
            var bytes = Utf8NoBom.GetBytes(serialized);

            using (var stream = new FileStream(tmpPath, FileMode.Create, System.IO.FileAccess.Write, FileShare.None))
            {
                if (_simulateAtomicWriteFailure)
                {
                    var partialLength = Math.Min(bytes.Length, 16);
                    stream.Write(bytes, 0, partialLength);
                    stream.Flush(flushToDisk: true);
                    throw new IOException("Simulated atomic write failure before commit.");
                }

                stream.Write(bytes, 0, bytes.Length);
                stream.Flush(flushToDisk: true);
            }

            File.Move(tmpPath, targetPath, overwrite: true);
            _lastAutosaveWriteError = string.Empty;
            _lastWrittenSavePointId = autosave.SavePointId;
            _diskAutosaveWriteCount += 1;
            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            TryDeleteFileQuietly(tmpPath);
            _lastAutosaveWriteError = _simulateAtomicWriteFailure
                ? "simulated_atomic_write_failure"
                : ex.Message;
            return false;
        }
    }

    private RewardSessionContextEnvelope BuildSessionContextEnvelope(RewardSessionRecord session)
    {
        var secondaryAutosaves = new List<PersistedSecondaryAutosave>();
        foreach (var entry in session.Entries)
        {
            if (!entry.IsCardChoice
                || string.IsNullOrEmpty(entry.CardChoiceContextId)
                || string.Equals(entry.CardChoiceContextId, session.ContextId, StringComparison.Ordinal))
            {
                continue;
            }

            var subAutosave = StateOwner.GetLatestAutosave(entry.CardChoiceContextId);
            if (subAutosave is not null)
            {
                secondaryAutosaves.Add(new PersistedSecondaryAutosave
                {
                    RunId = subAutosave.RunId,
                    SavePointId = subAutosave.SavePointId,
                    SchemaVersion = subAutosave.SchemaVersion,
                    StateJson = subAutosave.StateJson,
                    SavedAt = subAutosave.SavedAt,
                });
            }
        }

        return new RewardSessionContextEnvelope
        {
            ContextId = session.ContextId,
            NodeId = session.NodeId,
            NodeType = session.NodeType,
            Floor = session.FloorIndex,
            RewardPoolId = session.RewardPoolId,
            Source = session.Source,
            PrimaryCardRewardType = session.PrimaryCardRewardType,
            Entries = session.Entries.Select(SerializeEntryEnvelope).ToList(),
            LegacyOffers = session.LegacyOffers.Select(SerializeCardEnvelope).ToList(),
            SecondaryCardAutosaves = secondaryAutosaves,
            RunState = new PersistedRunStateEnvelope
            {
                Hp = _runContext.Hp,
                Gold = _runContext.Gold,
                Score = _runContext.Score,
                DeckCardIds = new List<string>(_runContext.DeckCardIds),
                RelicIds = new List<string>(_runContext.RelicIds),
                ConsumableIds = new List<string>(_runContext.ConsumableIds),
                CompletedNodes = _runContext.CompletedNodes,
                CompletedNodeIds = new List<string>(_runContext.CompletedNodeIds),
            },
        };
    }

    private static RewardSessionRecord BuildRestoredSessionRecord(
        RewardPresentationSnapshot restoredSnapshot,
        RewardSessionContextEnvelope context)
    {
        if (context is null)
        {
            throw new InvalidOperationException("Validated reward session context must not be null.");
        }

        var primaryOfferItems = restoredSnapshot.Candidates
            .Select(static c => new OfferItem(c.OfferItemId, c.CardId, c.Form, c.Route, c.Rarity))
            .ToArray();

        var entries = (context.Entries ?? new List<PersistedEntryEnvelope>()).Select(DeserializeEntryEnvelope).ToList();
        var legacyOffers = (context.LegacyOffers ?? new List<PersistedCardEnvelope>()).Select(DeserializeCardEnvelope).ToList();
        var primaryCardRewardType = context.PrimaryCardRewardType ?? string.Empty;
        var nodeId = context.NodeId ?? string.Empty;
        var nodeType = string.IsNullOrWhiteSpace(context.NodeType) ? restoredSnapshot.EncounterType : context.NodeType;
        var floor = Math.Max(1, context.Floor);
        var rewardPoolId = context.RewardPoolId ?? string.Empty;
        var source = string.IsNullOrWhiteSpace(context.Source) ? "shared-card-pool" : context.Source;

        var primaryCardEntry = SelectPrimaryCardChoiceEntry(entries);
        if (primaryCardEntry is not null)
        {
            primaryCardEntry.CardChoiceContextId = restoredSnapshot.OfferContextId;
            primaryCardEntry.OfferItems = primaryOfferItems;
        }

        return new RewardSessionRecord
        {
            RunId = restoredSnapshot.RunId,
            ContextId = restoredSnapshot.OfferContextId,
            NodeId = nodeId,
            NodeType = nodeType,
            EncounterType = restoredSnapshot.EncounterType,
            IsBossEncounter = restoredSnapshot.IsBossEncounter,
            FloorIndex = floor,
            RewardPoolId = rewardPoolId,
            Source = source,
            PrimaryCardRewardType = primaryCardRewardType,
            Provenance = restoredSnapshot.Provenance with { },
            PrimaryOfferItems = primaryOfferItems,
            Entries = entries,
            LegacyOffers = legacyOffers,
            ClaimWritebackCount = restoredSnapshot.SettlementStatus == RewardSettlementStatus.Claimed ? 1 : 0,
            SkipWritebackCount = restoredSnapshot.SettlementStatus == RewardSettlementStatus.Skipped ? 1 : 0,
            SettledAutosaveWritten = restoredSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled,
        };
    }

    private static RunInventoryContextRecord BuildRestoredRunContext(
        RewardSessionRecord session,
        PersistedRunStateEnvelope runState)
    {
        if (runState is null)
        {
            throw new InvalidOperationException("Validated reward run state must not be null.");
        }

        return new RunInventoryContextRecord
        {
            NodeId = session.NodeId,
            NodeType = session.NodeType,
            Floor = session.FloorIndex,
            Hp = runState.Hp,
            Gold = runState.Gold,
            Score = runState.Score,
            DeckCardIds = new List<string>(runState.DeckCardIds),
            RelicIds = new List<string>(runState.RelicIds),
            ConsumableIds = new List<string>(runState.ConsumableIds),
            CompletedNodes = runState.CompletedNodes,
            CompletedNodeIds = new List<string>(runState.CompletedNodeIds),
        };
    }

    private static global::Godot.Collections.Dictionary BuildGodotRunStateDictionary(RunInventoryContextRecord ctx)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "node_id", ctx.NodeId },
            { "node_type", ctx.NodeType },
            { "floor", ctx.Floor },
            { "hp", ctx.Hp },
            { "gold", ctx.Gold },
            { "score", ctx.Score },
            { "deck_card_ids", ToGodotStringArray(ctx.DeckCardIds) },
            { "relic_ids", ToGodotStringArray(ctx.RelicIds) },
            { "consumable_ids", ToGodotStringArray(ctx.ConsumableIds) },
            { "completed_nodes", ctx.CompletedNodes },
            { "completed_node_ids", ToGodotStringArray(ctx.CompletedNodeIds) },
        };
    }

    private static global::Godot.Collections.Array<string> ToGodotStringArray(IEnumerable<string> values)
    {
        var arr = new global::Godot.Collections.Array<string>();
        foreach (var value in values)
        {
            if (!string.IsNullOrWhiteSpace(value))
            {
                arr.Add(value.Trim());
            }
        }

        return arr;
    }

    private static PersistedEntryEnvelope SerializeEntryEnvelope(RewardEntryRecord entry)
    {
        var configItems = new List<PersistedConfigItem>();
        foreach (var pair in entry.Config)
        {
            configItems.Add(pair.Value switch
            {
                null => new PersistedConfigItem { Key = pair.Key, Kind = "null" },
                bool b => new PersistedConfigItem { Key = pair.Key, Kind = "bool", BoolValue = b },
                int n => new PersistedConfigItem { Key = pair.Key, Kind = "int", IntValue = n },
                long l => new PersistedConfigItem { Key = pair.Key, Kind = "int", IntValue = l },
                double d => new PersistedConfigItem { Key = pair.Key, Kind = "double", DoubleValue = d },
                float f => new PersistedConfigItem { Key = pair.Key, Kind = "double", DoubleValue = f },
                string s => new PersistedConfigItem { Key = pair.Key, Kind = "string", StringValue = s },
                _ => new PersistedConfigItem { Key = pair.Key, Kind = "string", StringValue = pair.Value.ToString() },
            });
        }

        return new PersistedEntryEnvelope
        {
            EntryId = entry.EntryId,
            RewardType = entry.RewardType,
            Title = entry.Title,
            Tooltip = entry.Tooltip,
            IconPath = entry.IconPath,
            ConfigItems = configItems,
            Cards = entry.Cards.Select(SerializeCardEnvelope).ToList(),
            CardChoiceContextId = entry.CardChoiceContextId,
            ResolutionState = entry.ResolutionState.ToString(),
        };
    }

    private static RewardEntryRecord DeserializeEntryEnvelope(PersistedEntryEnvelope env)
    {
        var config = new Dictionary<string, object?>(StringComparer.Ordinal);
        foreach (var item in env.ConfigItems ?? new List<PersistedConfigItem>())
        {
            config[item.Key] = item.Kind switch
            {
                "bool" => item.BoolValue,
                "int" => item.IntValue,
                "double" => item.DoubleValue,
                "string" => item.StringValue ?? string.Empty,
                _ => null,
            };
        }

        var cards = (env.Cards ?? new List<PersistedCardEnvelope>()).Select(DeserializeCardEnvelope).ToList();
        if (!TryParseEntryResolutionState(env.ResolutionState, out var state))
        {
            throw new InvalidOperationException(
                $"Unrecognized persisted reward entry resolution state '{env.ResolutionState}'.");
        }

        var record = new RewardEntryRecord
        {
            EntryId = env.EntryId,
            RewardType = env.RewardType,
            Title = env.Title,
            Tooltip = env.Tooltip,
            IconPath = env.IconPath,
            Config = config,
            Cards = cards,
            CardChoiceContextId = env.CardChoiceContextId ?? string.Empty,
            ResolutionState = state,
        };
        if (record.IsCardChoice && cards.Count > 0)
        {
            record.OfferItems = BuildOfferItems(record.RewardType, cards);
        }

        return record;
    }

    private static PersistedCardEnvelope SerializeCardEnvelope(RewardCardRecord card)
    {
        return new PersistedCardEnvelope
        {
            Id = card.Id,
            NameKey = card.NameKey,
            DescriptionKey = card.DescriptionKey,
            Name = card.Name,
            Description = card.Description,
            DisplayName = card.DisplayName,
            DisplayDescription = card.DisplayDescription,
            ArtPath = card.ArtPath,
            Form = card.Form,
            Rarity = card.Rarity,
            Selectable = card.Selectable,
            Source = card.Source,
            OfferIndex = card.OfferIndex,
        };
    }

    private static RewardCardRecord DeserializeCardEnvelope(PersistedCardEnvelope env)
    {
        return new RewardCardRecord
        {
            Id = env.Id,
            NameKey = env.NameKey,
            DescriptionKey = env.DescriptionKey,
            Name = env.Name,
            Description = env.Description,
            DisplayName = env.DisplayName,
            DisplayDescription = env.DisplayDescription,
            ArtPath = env.ArtPath,
            Form = env.Form,
            Rarity = env.Rarity,
            Selectable = env.Selectable,
            Source = env.Source,
            OfferIndex = env.OfferIndex,
        };
    }

    private static List<string> ReadDictStringList(global::Godot.Collections.Dictionary dict, string key)
    {
        var result = new List<string>();
        if (!dict.ContainsKey(key))
        {
            return result;
        }

        var raw = dict[key];
        if (raw.VariantType != Variant.Type.Array)
        {
            return result;
        }

        foreach (var item in raw.AsGodotArray())
        {
            var text = item.ToString().Trim();
            if (!string.IsNullOrEmpty(text))
            {
                result.Add(text);
            }
        }

        return result;
    }

    private static bool IsCardChoiceRewardType(string? rewardType)
    {
        return !string.IsNullOrWhiteSpace(rewardType)
            && rewardType.Trim().EndsWith("_card_choice", StringComparison.Ordinal);
    }

    private static bool TryParseEntryResolutionState(string? raw, out EntryResolutionState state)
    {
        if (string.IsNullOrWhiteSpace(raw)
            || !string.Equals(raw, raw.Trim(), StringComparison.Ordinal))
        {
            state = default;
            return false;
        }

        if (Enum.TryParse<EntryResolutionState>(raw, ignoreCase: false, out var parsed)
            && Enum.IsDefined(typeof(EntryResolutionState), parsed)
            && string.Equals(parsed.ToString(), raw, StringComparison.Ordinal))
        {
            state = parsed;
            return true;
        }

        state = default;
        return false;
    }

    private static bool ValidatePersistedRunState(PersistedRunStateEnvelope? runState, out string error)
    {
        if (runState is null)
        {
            error = "Reward session context is missing runState.";
            return false;
        }

        if (runState.Hp <= 0)
        {
            error = $"Reward session runState Hp ({runState.Hp}) must be greater than zero.";
            return false;
        }

        if (runState.Gold < 0)
        {
            error = $"Reward session runState Gold ({runState.Gold}) must be non-negative.";
            return false;
        }

        if (runState.CompletedNodes < 0)
        {
            error = $"Reward session runState CompletedNodes ({runState.CompletedNodes}) must be non-negative.";
            return false;
        }

        if (runState.DeckCardIds is null
            || runState.RelicIds is null
            || runState.ConsumableIds is null
            || runState.CompletedNodeIds is null)
        {
            error = "Reward session runState inventory collections must not be null.";
            return false;
        }

        error = string.Empty;
        return true;
    }

    private static PersistedEntryEnvelope? SelectPrimaryCardChoiceEnvelope(List<PersistedEntryEnvelope> entries)
    {
        PersistedEntryEnvelope? fallback = null;
        foreach (var entry in entries)
        {
            if (entry is null || !IsCardChoiceRewardType(entry.RewardType))
            {
                continue;
            }

            if (entry.Cards is not null && entry.Cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static bool ValidateCardListMatchesCandidates(
        List<PersistedCardEnvelope>? cards,
        IReadOnlyList<RewardCandidateView> candidates,
        string label,
        out string error)
    {
        if (cards is null || cards.Count != candidates.Count)
        {
            error = $"{label} card count does not match locked state_json candidates.";
            return false;
        }

        for (var i = 0; i < candidates.Count; i++)
        {
            var card = cards[i];
            if (card is null || !string.Equals(card.Id, candidates[i].CardId, StringComparison.Ordinal))
            {
                error = $"{label} card[{i}] id does not match locked state_json candidate '{candidates[i].CardId}'.";
                return false;
            }
        }

        error = string.Empty;
        return true;
    }

    private static bool ValidateSessionEntriesAgainstSnapshot(
        RewardSessionContextEnvelope sessionContext,
        RewardPresentationSnapshot restoredSnapshot,
        Dictionary<string, RewardPresentationSnapshot> secondarySnapshotsByContextId,
        out string error)
    {
        if (sessionContext.Entries is null)
        {
            error = "Reward session context entries collection must not be null.";
            return false;
        }

        if (sessionContext.Entries.Count == 0)
        {
            if (sessionContext.LegacyOffers is null || sessionContext.LegacyOffers.Count == 0)
            {
                error = "Reward session context must contain entries or legacyOffers.";
                return false;
            }

            if (secondarySnapshotsByContextId.Count != 0)
            {
                error = "Unexpected secondary card autosaves on an entryless reward session.";
                return false;
            }

            return ValidateCardListMatchesCandidates(
                sessionContext.LegacyOffers,
                restoredSnapshot.Candidates,
                "LegacyOffers",
                out error);
        }

        var parsedStates = new EntryResolutionState[sessionContext.Entries.Count];
        for (var i = 0; i < sessionContext.Entries.Count; i++)
        {
            var entry = sessionContext.Entries[i];
            if (entry is null || string.IsNullOrWhiteSpace(entry.RewardType))
            {
                error = $"Reward session entry[{i}] is null or missing rewardType.";
                return false;
            }

            if (!TryParseEntryResolutionState(entry.ResolutionState, out var parsedState))
            {
                error = $"Reward session entry '{entry.RewardType}' has unrecognized resolutionState '{entry.ResolutionState}'.";
                return false;
            }

            parsedStates[i] = parsedState;
        }

        var primaryCardEntry = SelectPrimaryCardChoiceEnvelope(sessionContext.Entries);
        if (primaryCardEntry is not null)
        {
            if (!string.IsNullOrWhiteSpace(primaryCardEntry.CardChoiceContextId)
                && !string.Equals(primaryCardEntry.CardChoiceContextId.Trim(), restoredSnapshot.OfferContextId, StringComparison.Ordinal))
            {
                error = "Primary card entry cardChoiceContextId does not match offerContextId.";
                return false;
            }

            if (!ValidateCardListMatchesCandidates(
                    primaryCardEntry.Cards,
                    restoredSnapshot.Candidates,
                    $"Primary card entry '{primaryCardEntry.RewardType}'",
                    out error))
            {
                return false;
            }
        }

        var isUnsettled = restoredSnapshot.SettlementStatus == RewardSettlementStatus.Unsettled;
        var expectedPrimarySettledState = restoredSnapshot.SettlementStatus == RewardSettlementStatus.Claimed
            ? EntryResolutionState.Claimed
            : EntryResolutionState.Skipped;
        var matchedSecondaryContextIds = new HashSet<string>(StringComparer.Ordinal);

        for (var i = 0; i < sessionContext.Entries.Count; i++)
        {
            var entry = sessionContext.Entries[i];
            var entryState = parsedStates[i];
            if (isUnsettled)
            {
                if (entryState != EntryResolutionState.Unresolved)
                {
                    error = $"Unsettled reward_lock envelope contains non-Unresolved entry '{entry.RewardType}' ({entryState}).";
                    return false;
                }
            }
            else
            {
                if (entryState == EntryResolutionState.Unresolved)
                {
                    error = $"Settled reward_settled envelope still contains Unresolved entry '{entry.RewardType}'.";
                    return false;
                }

                if (ReferenceEquals(entry, primaryCardEntry) && entryState != expectedPrimarySettledState)
                {
                    error = $"Primary card entry '{entry.RewardType}' resolutionState '{entryState}' does not match settled status '{restoredSnapshot.SettlementStatus}'.";
                    return false;
                }
            }

            if (!IsCardChoiceRewardType(entry.RewardType) || ReferenceEquals(entry, primaryCardEntry))
            {
                continue;
            }

            var subContextId = NormalizeText(entry.CardChoiceContextId);
            if (string.IsNullOrEmpty(subContextId)
                || !secondarySnapshotsByContextId.TryGetValue(subContextId, out var subSnap))
            {
                error = $"Secondary card choice entry '{entry.RewardType}' is missing a validated secondary autosave.";
                return false;
            }

            matchedSecondaryContextIds.Add(subSnap.OfferContextId);
            if (!string.Equals(subSnap.RunId, restoredSnapshot.RunId, StringComparison.Ordinal))
            {
                error = $"Secondary card choice entry '{entry.RewardType}' RunId does not match primary RunId.";
                return false;
            }

            if (!ValidateCardListMatchesCandidates(
                    entry.Cards,
                    subSnap.Candidates,
                    $"Secondary card entry '{entry.RewardType}'",
                    out error))
            {
                return false;
            }

            if (isUnsettled)
            {
                if (subSnap.SettlementStatus != RewardSettlementStatus.Unsettled)
                {
                    error = $"Secondary card choice '{entry.RewardType}' must be Unsettled on reward_lock envelope.";
                    return false;
                }
            }
            else
            {
                if (subSnap.SettlementStatus == RewardSettlementStatus.Unsettled)
                {
                    error = $"Secondary card choice '{entry.RewardType}' must be settled on reward_settled envelope.";
                    return false;
                }

                var expectedSubState = subSnap.SettlementStatus == RewardSettlementStatus.Claimed
                    ? EntryResolutionState.Claimed
                    : EntryResolutionState.Skipped;
                if (entryState != expectedSubState)
                {
                    error = $"Secondary card choice '{entry.RewardType}' resolutionState '{entryState}' does not match secondary autosave status '{subSnap.SettlementStatus}'.";
                    return false;
                }
            }
        }

        if (matchedSecondaryContextIds.Count != secondarySnapshotsByContextId.Count)
        {
            error = "Reward session context contains unreferenced secondary card autosaves.";
            return false;
        }

        error = string.Empty;
        return true;
    }

    private static RewardEnvelopeValidationOutcome BlockedOutcome(
        RewardContinueFailureCategory category,
        string errorCode,
        string errorMessage)
    {
        return new RewardEnvelopeValidationOutcome
        {
            LoadValidation = new ContinueLoadValidationResult(false, errorCode, errorMessage),
            FailureCategory = category,
            RecoveryOptions = BlockedRecoveryOptions,
            CoreValidation = null,
            SessionContext = null,
        };
    }

    private static global::Godot.Collections.Dictionary BuildBlockedContinueDictionary(
        RewardContinueFailureCategory category,
        string errorCode,
        string errorMessage)
    {
        var recovery = new global::Godot.Collections.Array<string>();
        foreach (var opt in BlockedRecoveryOptions)
        {
            recovery.Add(opt);
        }

        return new global::Godot.Collections.Dictionary
        {
            { "ok", false },
            { "category", category.ToString() },
            { "error_code", errorCode },
            { "error_message", errorMessage },
            { "recovery_options", recovery },
        };
    }

    private static string MapContinueFailureErrorCode(RewardContinueFailureCategory category, string? coreErrorCode)
    {
        return category switch
        {
            RewardContinueFailureCategory.VersionIncompatible => "migration_failed",
            RewardContinueFailureCategory.Corrupt => "invalid_integrity",
            RewardContinueFailureCategory.ValidationFailed => string.IsNullOrWhiteSpace(coreErrorCode)
                ? RewardCommandErrorCodes.ValidationFailedSave
                : coreErrorCode,
            _ => "invalid_integrity",
        };
    }

    private static bool TryReadJsonString(JsonElement root, string propertyName, out string value)
    {
        value = string.Empty;
        if (!root.TryGetProperty(propertyName, out var element) || element.ValueKind != JsonValueKind.String)
        {
            return false;
        }

        var text = element.GetString();
        if (string.IsNullOrWhiteSpace(text))
        {
            return false;
        }

        value = text;
        return true;
    }

    private static bool TryReadJsonDateTimeOffset(JsonElement root, string propertyName, out DateTimeOffset value)
    {
        value = default;
        if (!TryReadJsonString(root, propertyName, out var raw))
        {
            return false;
        }

        return DateTimeOffset.TryParse(raw, out value);
    }

    private static bool IsSupportedOuterSchemaVersion(string schemaVersion)
    {
        var parts = schemaVersion.Split('.');
        return parts.Length > 0 && int.TryParse(parts[0], out var major) && major == 1;
    }

    private static string ExtractContextIdFromSavePoint(string savePointId)
    {
        if (savePointId.StartsWith(RewardProductionStateOwner.LockSavePointPrefix, StringComparison.Ordinal))
        {
            return savePointId[RewardProductionStateOwner.LockSavePointPrefix.Length..];
        }

        if (savePointId.StartsWith(RewardProductionStateOwner.SettledSavePointPrefix, StringComparison.Ordinal))
        {
            return savePointId[RewardProductionStateOwner.SettledSavePointPrefix.Length..];
        }

        return string.Empty;
    }

    private static string ComputeSha256Hex(string content)
    {
        var bytes = Encoding.UTF8.GetBytes(content);
        return Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    }

    private static string ResolveAbsoluteFilePath(string path)
    {
        var trimmed = path.Trim();
        if (trimmed.StartsWith("user://", StringComparison.OrdinalIgnoreCase)
            || trimmed.StartsWith("res://", StringComparison.OrdinalIgnoreCase))
        {
            return ProjectSettings.GlobalizePath(trimmed);
        }

        return Path.GetFullPath(trimmed);
    }

    private static void TryDeleteFileQuietly(string filePath)
    {
        try
        {
            if (File.Exists(filePath))
            {
                File.Delete(filePath);
            }
        }
        catch (Exception)
        {
            // Ignore cleanup failure for temporary staging file.
        }
    }
}
