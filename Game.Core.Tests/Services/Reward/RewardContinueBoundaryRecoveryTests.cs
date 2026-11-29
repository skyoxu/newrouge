using System;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using FluentAssertions;
using Game.Core.Contracts;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;
using Game.Core.Services;
using Game.Core.Services.Reward;
using Xunit;

namespace Game.Core.Tests.Services.Reward;

public sealed class RewardContinueBoundaryRecoveryTests
{
    private static readonly DateTimeOffset BaseTimestamp = new(2026, 11, 30, 8, 0, 0, TimeSpan.Zero);

    private static OfferItem[] BuildStandardCandidates() =>
    [
        new OfferItem("common_card_choice:0:card.warrior.heavy_strike", "card.warrior.heavy_strike", CardForm.Base, null, "Common"),
        new OfferItem("common_card_choice:1:card.warrior.cleave", "card.warrior.cleave", CardForm.Base, null, "Common"),
        new OfferItem("common_card_choice:2:card.warrior.defend", "card.warrior.defend", CardForm.Base, null, "Common"),
    ];

    private static OfferProvenance BuildStandardProvenance(
        string nodeId = "act1:combat:floor1:combat-01",
        long streamPosition = 42) =>
        new(
            SourceType: OfferSourceType.Reward,
            SourceId: "reward.act1.normal_1",
            Act: 1,
            Floor: 1,
            NodeId: nodeId,
            Difficulty: 0,
            RngStream: RngStreamType.Offer,
            StreamPosition: streamPosition);

    [Fact]
    public void ShouldRestoreExactLockedOffersAndAllowSingleConfirm_WhenContinuingFromBoundaryOneLockAutosave()
    {
        var originalService = new RewardProductionCommandService();
        const string runId = "run-56-01";
        const string contextId = "act1:combat:floor1:combat-01";

        var entered = originalService.EnterAndLockOffers(
            runId: runId,
            offerContextId: contextId,
            candidates: BuildStandardCandidates(),
            provenance: BuildStandardProvenance(contextId, streamPosition: 77),
            encounterType: "normal",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);

        entered.IsSuccess.Should().BeTrue();
        entered.AutosaveWritten.Should().NotBeNull();
        entered.AutosaveWritten!.SavePointId.Should().Be($"reward_lock:{contextId}");
        entered.Snapshot!.AutosaveWriteCount.Should().Be(1);

        var restoredService = new RewardProductionCommandService();
        var restore = restoredService.ValidateAndRestoreContinue(
            entered.AutosaveWritten,
            timestampUtc: BaseTimestamp.AddMinutes(5));

        restore.ContinueAllowed.Should().BeTrue();
        restore.FailureCategory.Should().Be(RewardContinueFailureCategory.None);
        restore.ErrorCode.Should().BeNull();
        restore.RestoredSnapshot.Should().NotBeNull();

        var snap = restore.RestoredSnapshot!;
        snap.StableIds.Should().Equal(entered.Snapshot.StableIds);
        snap.DisplayOrder.Should().Equal(entered.Snapshot.DisplayOrder);
        snap.Candidates.Select(c => c.CardId).Should().Equal(entered.Snapshot.Candidates.Select(c => c.CardId));
        snap.Provenance.Should().Be(entered.Snapshot.Provenance);
        snap.OfferLock.RngStream.Should().Be(RngStreamType.Offer);
        snap.Provenance.StreamPosition.Should().Be(77);
        snap.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        snap.AutosaveWriteCount.Should().Be(1);
        snap.CommittedWritebackCount.Should().Be(0);

        // Repeated snapshot reads and previews must never advance RNG or trigger autosave writes.
        var read1 = restoredService.GetPresentationSnapshot(contextId);
        var preview1 = restoredService.PreviewSelectionOrReturn(contextId, highlightedIndex: 1);
        var preview2 = restoredService.PreviewSelectionOrReturn(contextId, highlightedIndex: 2);
        var previewClear = restoredService.PreviewSelectionOrReturn(contextId, highlightedIndex: null);

        read1!.Provenance.StreamPosition.Should().Be(77);
        preview1!.AutosaveWriteCount.Should().Be(1);
        preview2!.DisplayOrder.Should().Equal(entered.Snapshot.DisplayOrder);
        previewClear!.StableIds.Should().Equal(entered.Snapshot.StableIds);

        // Valid single confirm transitions autosave count 1 -> 2 and locks out duplicates.
        var confirm = restoredService.Confirm(contextId, selectedIndex: 2, timestampUtc: BaseTimestamp.AddMinutes(6));
        confirm.IsSuccess.Should().BeTrue();
        confirm.WritebackCommitted.Should().BeTrue();
        confirm.CardGranted.Should().BeTrue();
        confirm.TargetRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        confirm.Snapshot!.SelectedCardId.Should().Be("card.warrior.defend");
        confirm.Snapshot.AutosaveWriteCount.Should().Be(2);
        confirm.AutosaveWritten.Should().NotBeNull();
        confirm.AutosaveWritten!.SavePointId.Should().Be($"reward_settled:{contextId}");

        var duplicateConfirm = restoredService.Confirm(contextId, selectedIndex: 0, timestampUtc: BaseTimestamp.AddMinutes(7));
        duplicateConfirm.IsSuccess.Should().BeFalse();
        duplicateConfirm.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        duplicateConfirm.WritebackCommitted.Should().BeFalse();
        duplicateConfirm.CardGranted.Should().BeFalse();
        duplicateConfirm.AutosaveWritten.Should().BeNull();
    }

    [Fact]
    public void ShouldRestoreExactLockedOffersAndAllowSingleSkip_WhenContinuingFromBoundaryOneLockAutosave()
    {
        var originalService = new RewardProductionCommandService();
        const string runId = "run-56-02";
        const string contextId = "act1:combat:floor2:combat-02";

        var entered = originalService.EnterAndLockOffers(
            runId: runId,
            offerContextId: contextId,
            candidates: BuildStandardCandidates(),
            provenance: BuildStandardProvenance(contextId, streamPosition: 108),
            encounterType: "elite",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);

        var restoredService = new RewardProductionCommandService();
        var restore = restoredService.ValidateAndRestoreContinue(entered.AutosaveWritten);
        restore.ContinueAllowed.Should().BeTrue();

        var skip = restoredService.Skip(contextId, priorHighlightedIndex: 1, timestampUtc: BaseTimestamp.AddMinutes(2));
        skip.IsSuccess.Should().BeTrue();
        skip.WritebackCommitted.Should().BeTrue();
        skip.CardGranted.Should().BeFalse();
        skip.TargetRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        skip.Snapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Skipped);
        skip.Snapshot.AutosaveWriteCount.Should().Be(2);
        skip.AutosaveWritten!.SavePointId.Should().Be($"reward_settled:{contextId}");

        var duplicateSkip = restoredService.Skip(contextId, priorHighlightedIndex: null);
        duplicateSkip.IsSuccess.Should().BeFalse();
        duplicateSkip.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        duplicateSkip.WritebackCommitted.Should().BeFalse();
    }

    [Fact]
    public void ShouldBlockDuplicateClaimsAndResolveMapRouteIdempotently_WhenContinuingFromBoundaryTwoClaimedAutosave()
    {
        var originalService = new RewardProductionCommandService();
        const string runId = "run-56-03";
        const string contextId = "act1:combat:floor1:combat-03";

        originalService.EnterAndLockOffers(
            runId,
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId, streamPosition: 19),
            encounterType: "normal",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);

        var confirmed = originalService.Confirm(contextId, selectedIndex: 1, timestampUtc: BaseTimestamp.AddSeconds(10));
        confirmed.IsSuccess.Should().BeTrue();
        confirmed.AutosaveWritten!.SavePointId.Should().Be($"reward_settled:{contextId}");

        var restoredService = new RewardProductionCommandService();
        var restore = restoredService.ValidateAndRestoreContinue(confirmed.AutosaveWritten);

        restore.ContinueAllowed.Should().BeTrue();
        restore.RestoredSnapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Claimed);
        restore.RestoredSnapshot.SelectedIndex.Should().Be(1);
        restore.RestoredSnapshot.SelectedCardId.Should().Be("card.warrior.cleave");
        restore.RestoredSnapshot.CommittedWritebackCount.Should().Be(1);
        restore.RestoredSnapshot.AutosaveWriteCount.Should().Be(2);

        var postConfirm = restoredService.Confirm(contextId, selectedIndex: 0);
        var postSkip = restoredService.Skip(contextId);
        postConfirm.IsSuccess.Should().BeFalse();
        postConfirm.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        postConfirm.WritebackCommitted.Should().BeFalse();
        postConfirm.CardGranted.Should().BeFalse();
        postSkip.IsSuccess.Should().BeFalse();
        postSkip.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        postSkip.WritebackCommitted.Should().BeFalse();

        var firstRoute = restoredService.ResolveRouteReturn(contextId, uncommittedPreview: false);
        var secondRoute = restoredService.ResolveRouteReturn(contextId, uncommittedPreview: false);
        firstRoute.IsSuccess.Should().BeTrue();
        firstRoute.TransitionCommitted.Should().BeTrue();
        firstRoute.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        firstRoute.TotalTransitions.Should().Be(1);

        secondRoute.IsSuccess.Should().BeTrue();
        secondRoute.TransitionCommitted.Should().BeFalse();
        secondRoute.AlreadyTransitioned.Should().BeTrue();
        secondRoute.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        secondRoute.TotalTransitions.Should().Be(1);
    }

    [Fact]
    public void ShouldBlockDuplicateClaimsAndResolveBossSettlementIdempotently_WhenContinuingFromBoundaryTwoBossSkippedAutosave()
    {
        var originalService = new RewardProductionCommandService();
        const string runId = "run-56-04";
        const string contextId = "act1:boss:floor5:boss-01";

        originalService.EnterAndLockOffers(
            runId,
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId, streamPosition: 505),
            encounterType: "boss",
            isBossEncounter: true,
            timestampUtc: BaseTimestamp);

        var skipped = originalService.Skip(contextId, timestampUtc: BaseTimestamp.AddSeconds(15));
        skipped.IsSuccess.Should().BeTrue();
        skipped.TargetRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);

        var restoredService = new RewardProductionCommandService();
        var restore = restoredService.ValidateAndRestoreContinue(skipped.AutosaveWritten);

        restore.ContinueAllowed.Should().BeTrue();
        restore.RestoredSnapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Skipped);
        restore.RestoredSnapshot.IsBossEncounter.Should().BeTrue();
        restore.RestoredSnapshot.ResolvedNextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);

        restoredService.Confirm(contextId, 0).IsSuccess.Should().BeFalse();
        restoredService.Skip(contextId).IsSuccess.Should().BeFalse();

        var route1 = restoredService.ResolveRouteReturn(contextId, uncommittedPreview: false);
        var route2 = restoredService.ResolveRouteReturn(contextId, uncommittedPreview: false);
        route1.IsSuccess.Should().BeTrue();
        route1.NextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);
        route1.TotalTransitions.Should().Be(1);
        route2.TransitionCommitted.Should().BeFalse();
        route2.AlreadyTransitioned.Should().BeTrue();
        route2.NextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);
    }

    [Fact]
    public void ShouldFailClosedWithCorruptCategory_WhenAutosaveJsonIsMalformedOrTruncated()
    {
        var service = new RewardProductionCommandService();

        var nullResult = service.ValidateAndRestoreContinue(null);
        nullResult.ContinueAllowed.Should().BeFalse();
        nullResult.FailureCategory.Should().Be(RewardContinueFailureCategory.Corrupt);
        nullResult.ErrorCode.Should().Be(RewardCommandErrorCodes.CorruptSave);
        nullResult.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        nullResult.GateDecision.EnterGameAllowed.Should().BeFalse();
        nullResult.GateDecision.StateAdvanced.Should().BeFalse();
        nullResult.RestoredSnapshot.Should().BeNull();

        var truncatedAutosave = new AutosaveSnapshot(
            RunId: "run-56-05",
            SavePointId: "reward_lock:act1:combat:floor1:combat-01",
            SchemaVersion: RewardProductionStateOwner.StateSchemaVersion,
            StateJson: "{\"runId\":\"run-56-05\",\"offerContextId\":",
            SavedAt: BaseTimestamp);

        var truncatedResult = service.ValidateAndRestoreContinue(truncatedAutosave);
        truncatedResult.ContinueAllowed.Should().BeFalse();
        truncatedResult.FailureCategory.Should().Be(RewardContinueFailureCategory.Corrupt);
        truncatedResult.ErrorCode.Should().Be(RewardCommandErrorCodes.CorruptSave);
        truncatedResult.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        truncatedResult.RestoredSnapshot.Should().BeNull();
        truncatedAutosave.StateJson.Should().Be("{\"runId\":\"run-56-05\",\"offerContextId\":");
    }

    [Fact]
    public void ShouldFailClosedWithVersionIncompatibleCategory_WhenSchemaVersionIsUnsupported()
    {
        var sourceService = new RewardProductionCommandService();
        const string contextId = "act1:combat:floor1:combat-06";
        var validAutosave = sourceService.EnterAndLockOffers(
            "run-56-06",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId),
            timestampUtc: BaseTimestamp).AutosaveWritten!;

        var legacyMajorAutosave = validAutosave with { SchemaVersion = "999.0.0" };
        var futureRewardSchemaAutosave = validAutosave with { SchemaVersion = "newrouge.reward-state.v2" };

        var targetService = new RewardProductionCommandService();
        var legacyRes = targetService.ValidateAndRestoreContinue(legacyMajorAutosave);
        var futureRes = targetService.ValidateAndRestoreContinue(futureRewardSchemaAutosave);

        legacyRes.ContinueAllowed.Should().BeFalse();
        legacyRes.FailureCategory.Should().Be(RewardContinueFailureCategory.VersionIncompatible);
        legacyRes.ErrorCode.Should().Be(RewardCommandErrorCodes.VersionIncompatibleSave);
        legacyRes.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        legacyRes.RestoredSnapshot.Should().BeNull();

        futureRes.ContinueAllowed.Should().BeFalse();
        futureRes.FailureCategory.Should().Be(RewardContinueFailureCategory.VersionIncompatible);
        futureRes.ErrorCode.Should().Be(RewardCommandErrorCodes.VersionIncompatibleSave);
        futureRes.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        futureRes.RestoredSnapshot.Should().BeNull();
        futureRewardSchemaAutosave.StateJson.Should().Be(validAutosave.StateJson);
    }

    [Fact]
    public void ShouldFailClosedWithValidationFailed_WhenDisplayOrderOrCardIdIsTampered()
    {
        var sourceService = new RewardProductionCommandService();
        const string contextId = "act1:combat:floor1:combat-07";
        var validAutosave = sourceService.EnterAndLockOffers(
            "run-56-07",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId),
            timestampUtc: BaseTimestamp).AutosaveWritten!;

        // Tamper 1: swap DisplayOrder[0] and DisplayOrder[1]
        var reorderedNode = JsonNode.Parse(validAutosave.StateJson)!.AsObject();
        var displayOrder = reorderedNode["displayOrder"]!.AsArray();
        var first = displayOrder[0]!.GetValue<string>();
        var second = displayOrder[1]!.GetValue<string>();
        displayOrder[0] = second;
        displayOrder[1] = first;
        var reorderedAutosave = validAutosave with { StateJson = reorderedNode.ToJsonString() };

        // Tamper 2: mutate Candidates[0].CardId
        var swappedCardNode = JsonNode.Parse(validAutosave.StateJson)!.AsObject();
        swappedCardNode["candidates"]!.AsArray()[0]!.AsObject()["cardId"] = "card.warrior.forged";
        var swappedCardAutosave = validAutosave with { StateJson = swappedCardNode.ToJsonString() };

        var targetService = new RewardProductionCommandService();
        var reorderResult = targetService.ValidateAndRestoreContinue(reorderedAutosave);
        var cardSwapResult = targetService.ValidateAndRestoreContinue(swappedCardAutosave);

        reorderResult.ContinueAllowed.Should().BeFalse();
        reorderResult.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        reorderResult.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);
        reorderResult.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        reorderResult.RestoredSnapshot.Should().BeNull();

        cardSwapResult.ContinueAllowed.Should().BeFalse();
        cardSwapResult.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        cardSwapResult.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);
        cardSwapResult.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        cardSwapResult.RestoredSnapshot.Should().BeNull();
    }

    [Fact]
    public void ShouldFailClosedWithValidationFailed_WhenSettlementStatusDisagreesWithSavePointBoundary()
    {
        var sourceService = new RewardProductionCommandService();
        const string contextId = "act1:combat:floor1:combat-08";

        var lockAutosave = sourceService.EnterAndLockOffers(
            "run-56-08",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId),
            timestampUtc: BaseTimestamp).AutosaveWritten!;
        var settledAutosave = sourceService.Confirm(contextId, selectedIndex: 0, timestampUtc: BaseTimestamp.AddSeconds(5)).AutosaveWritten!;

        var unsettledUnderSettledPrefix = lockAutosave with { SavePointId = $"reward_settled:{contextId}" };
        var claimedUnderLockPrefix = settledAutosave with { SavePointId = $"reward_lock:{contextId}" };
        var midCombatSavePoint = lockAutosave with { SavePointId = "combat_mid_turn" };

        var targetService = new RewardProductionCommandService();

        var res1 = targetService.ValidateAndRestoreContinue(unsettledUnderSettledPrefix);
        var res2 = targetService.ValidateAndRestoreContinue(claimedUnderLockPrefix);
        var res3 = targetService.ValidateAndRestoreContinue(midCombatSavePoint);

        res1.ContinueAllowed.Should().BeFalse();
        res1.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        res1.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        res2.ContinueAllowed.Should().BeFalse();
        res2.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        res2.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        res3.ContinueAllowed.Should().BeFalse();
        res3.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        res3.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
    }

    [Fact]
    public void ShouldPreserveExistingLiveContextUnchanged_WhenValidationOfConflictingOrCorruptContinueFails()
    {
        var liveService = new RewardProductionCommandService();
        const string contextId = "act1:combat:floor1:combat-09";

        var alphaEnter = liveService.EnterAndLockOffers(
            "run-alpha",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId, streamPosition: 33),
            timestampUtc: BaseTimestamp);

        var otherService = new RewardProductionCommandService();
        var betaAutosave = otherService.EnterAndLockOffers(
            "run-beta",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId, streamPosition: 99),
            timestampUtc: BaseTimestamp).AutosaveWritten!;

        var conflictResult = liveService.ValidateAndRestoreContinue(betaAutosave);
        conflictResult.ContinueAllowed.Should().BeFalse();
        conflictResult.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        conflictResult.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        var corruptResult = liveService.ValidateAndRestoreContinue(betaAutosave with { StateJson = "not-json" });
        corruptResult.ContinueAllowed.Should().BeFalse();
        corruptResult.FailureCategory.Should().Be(RewardContinueFailureCategory.Corrupt);

        var stillLive = liveService.GetPresentationSnapshot(contextId);
        stillLive.Should().NotBeNull();
        stillLive!.RunId.Should().Be("run-alpha");
        stillLive.Provenance.StreamPosition.Should().Be(33);
        stillLive.DisplayOrder.Should().Equal(alphaEnter.Snapshot!.DisplayOrder);
        stillLive.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
    }

    [Fact]
    public void ShouldNeverAdvanceRngOrWriteExtraAutosaves_WhenReEnteringPreviewingAndReadingSnapshots()
    {
        var service = new RewardProductionCommandService();
        const string contextId = "act1:combat:floor1:combat-10";

        var initial = service.EnterAndLockOffers(
            "run-56-10",
            contextId,
            BuildStandardCandidates(),
            BuildStandardProvenance(contextId, streamPosition: 64),
            timestampUtc: BaseTimestamp);

        var reEntry = service.EnterAndLockOffers(
            "run-56-10",
            contextId,
            [new OfferItem("other:0:card.other", "card.other", CardForm.Base, null, "Rare")],
            BuildStandardProvenance(contextId, streamPosition: 9999),
            timestampUtc: BaseTimestamp.AddSeconds(30));
        var snap = service.GetPresentationSnapshot(contextId);
        var preview = service.PreviewSelectionOrReturn(contextId, highlightedIndex: 0);
        var uncommittedReturn = service.ResolveRouteReturn(contextId, uncommittedPreview: true);

        reEntry.IsSuccess.Should().BeTrue();
        reEntry.IsReEntry.Should().BeTrue();
        reEntry.AutosaveWritten.Should().BeNull();
        reEntry.Snapshot!.DisplayOrder.Should().Equal(initial.Snapshot!.DisplayOrder);
        reEntry.Snapshot.StableIds.Should().Equal(initial.Snapshot.StableIds);
        reEntry.Snapshot.Provenance.StreamPosition.Should().Be(64);
        reEntry.Snapshot.Provenance.RngStream.Should().Be(RngStreamType.Offer);
        reEntry.Snapshot.AutosaveWriteCount.Should().Be(1);

        snap!.AutosaveWriteCount.Should().Be(1);
        preview!.Provenance.StreamPosition.Should().Be(64);
        uncommittedReturn.IsSuccess.Should().BeTrue();
        uncommittedReturn.TransitionCommitted.Should().BeFalse();
        uncommittedReturn.NextRoute.Should().Be(RewardRouteOwnershipService.RewardRoute);
        service.StateOwner.GetAutosaveHistory(contextId).Should().HaveCount(1);
    }
}
