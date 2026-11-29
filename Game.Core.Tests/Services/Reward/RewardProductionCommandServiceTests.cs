using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;
using FluentAssertions;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;
using Game.Core.Services;
using Game.Core.Services.Reward;
using Xunit;

namespace Game.Core.Tests.Services.Reward;

public sealed class RewardProductionCommandServiceTests
{
    private static readonly DateTimeOffset BaseTimestamp = new(2026, 11, 29, 12, 0, 0, TimeSpan.Zero);

    private static OfferItem[] BuildStandardCandidates() =>
    [
        new OfferItem("offer-alpha", "card-slash", CardForm.Base, null, "common"),
        new OfferItem("offer-beta", "card-guard", CardForm.U1A, UpgradeRoute.A, "uncommon"),
        new OfferItem("offer-gamma", "card-fury", CardForm.U1B, UpgradeRoute.B, "rare"),
    ];

    private static OfferProvenance BuildStandardProvenance(long streamPosition = 7) =>
        new(
            SourceType: OfferSourceType.Reward,
            SourceId: "pool-act1-normal",
            Act: 1,
            Floor: 3,
            NodeId: "combat-node-03",
            Difficulty: 1,
            RngStream: "offer",
            StreamPosition: streamPosition);

    [Fact]
    public void ShouldLockOffersAndEmitEventsAndBoundaryOneAutosave_WhenEnteringRewardContextFirstTime()
    {
        var service = new RewardProductionCommandService();
        var candidates = BuildStandardCandidates();
        var provenance = BuildStandardProvenance(streamPosition: 12);

        var enter = service.EnterAndLockOffers(
            runId: "run-01",
            offerContextId: "reward-ctx-01",
            candidates: candidates,
            provenance: provenance,
            timestampUtc: BaseTimestamp);

        enter.IsSuccess.Should().BeTrue();
        enter.IsReEntry.Should().BeFalse();
        enter.ErrorCode.Should().BeNull();
        enter.Snapshot.Should().NotBeNull();
        enter.Snapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        enter.Snapshot.Candidates.Select(c => c.OfferItemId).Should().Equal("offer-alpha", "offer-beta", "offer-gamma");
        enter.Snapshot.DisplayOrder.Should().Equal("offer-alpha", "offer-beta", "offer-gamma");
        enter.Snapshot.StableIds.Should().HaveCount(3);
        enter.Snapshot.Candidates.Select(c => c.StableId).Should().BeSubsetOf(enter.Snapshot.StableIds);
        enter.Snapshot.CommittedWritebackCount.Should().Be(0);
        enter.Snapshot.AutosaveWriteCount.Should().Be(1);
        enter.Snapshot.Provenance.StreamPosition.Should().Be(12);

        enter.LockedEvent.Should().NotBeNull();
        enter.LockedEvent!.OfferContextId.Should().Be("reward-ctx-01");
        enter.LockedEvent.DisplayOrder.Should().Equal(enter.Snapshot.DisplayOrder);
        enter.LockedEvent.StableIds.Should().Equal(enter.Snapshot.StableIds);

        enter.PresentedEvent.Should().NotBeNull();
        enter.PresentedEvent!.CandidateIds.Should().Equal(enter.Snapshot.DisplayOrder);

        enter.AutosaveWritten.Should().NotBeNull();
        enter.AutosaveWritten!.SavePointId.Should().Be("reward_lock:reward-ctx-01");
        enter.AutosaveWritten.SchemaVersion.Should().Be(RewardProductionStateOwner.StateSchemaVersion);
        service.StateOwner.GetAutosaveHistory("reward-ctx-01").Should().HaveCount(1);
    }

    [Fact]
    public void ShouldPreserveLockedOrderAndZeroRngAdvancement_WhenReEnteringOrReadingOrPreviewing()
    {
        var service = new RewardProductionCommandService();
        var firstCandidates = BuildStandardCandidates();
        var initialProvenance = BuildStandardProvenance(streamPosition: 21);

        var first = service.EnterAndLockOffers(
            "run-02",
            "reward-ctx-02",
            firstCandidates,
            initialProvenance,
            timestampUtc: BaseTimestamp);

        var differentCandidates = new[]
        {
            new OfferItem("offer-z", "card-different-1", CardForm.Base, null, "common"),
            new OfferItem("offer-y", "card-different-2", CardForm.Base, null, "common"),
        };
        var shiftedProvenance = BuildStandardProvenance(streamPosition: 999);

        var reEntry = service.EnterAndLockOffers(
            "run-02",
            "reward-ctx-02",
            differentCandidates,
            shiftedProvenance,
            timestampUtc: BaseTimestamp.AddSeconds(5));
        var readOnlyView = service.GetPresentationSnapshot("reward-ctx-02");
        var previewHighlighted = service.PreviewSelectionOrReturn("reward-ctx-02", highlightedIndex: 2);
        var previewCleared = service.PreviewSelectionOrReturn("reward-ctx-02", highlightedIndex: null);

        reEntry.IsSuccess.Should().BeTrue();
        reEntry.IsReEntry.Should().BeTrue();
        reEntry.LockedEvent.Should().BeNull();
        reEntry.AutosaveWritten.Should().BeNull();
        reEntry.Snapshot!.DisplayOrder.Should().Equal(first.Snapshot!.DisplayOrder);
        reEntry.Snapshot.StableIds.Should().Equal(first.Snapshot.StableIds);
        reEntry.Snapshot.Candidates.Select(c => c.CardId).Should().Equal("card-slash", "card-guard", "card-fury");
        reEntry.Snapshot.Provenance.StreamPosition.Should().Be(21);
        reEntry.Snapshot.AutosaveWriteCount.Should().Be(1);

        readOnlyView!.DisplayOrder.Should().Equal(first.Snapshot.DisplayOrder);
        previewHighlighted!.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        previewHighlighted.SelectedIndex.Should().BeNull();
        previewCleared!.OfferLock.StableIds.Should().Equal(first.Snapshot.OfferLock.StableIds);
        previewCleared.Provenance.StreamPosition.Should().Be(21);
        previewCleared.CommittedWritebackCount.Should().Be(0);
        previewCleared.AutosaveWriteCount.Should().Be(1);
        service.StateOwner.GetAutosaveHistory("reward-ctx-02").Should().HaveCount(1);
    }

    [Fact]
    public void ShouldPreventMutationOfSnapshotCollectionsAndIgnoreCallerArrayEdits_WhenReadingPresentationSnapshot()
    {
        var service = new RewardProductionCommandService();
        var callerArray = BuildStandardCandidates();

        var enter = service.EnterAndLockOffers(
            "run-03",
            "reward-ctx-03",
            callerArray,
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);

        callerArray[0] = new OfferItem("tampered", "card-tampered", CardForm.Ultimate, null, "legendary");

        var snapshot = service.GetPresentationSnapshot("reward-ctx-03")!;
        snapshot.Candidates[0].OfferItemId.Should().Be("offer-alpha");
        snapshot.Candidates[0].CardId.Should().Be("card-slash");

        Action mutateCandidates = () => ((IList<RewardCandidateView>)snapshot.Candidates)[0] =
            new RewardCandidateView(0, "hack", "hack", "hack", CardForm.Base, null, "common");
        Action clearCandidates = () => ((IList<RewardCandidateView>)snapshot.Candidates).Clear();
        Action mutateDisplayOrder = () => ((IList<string>)snapshot.DisplayOrder)[0] = "hack";
        Action mutateStableIds = () => ((IList<string>)snapshot.StableIds)[0] = "hack";
        Action mutateLockStableIds = () => ((IList<string>)snapshot.OfferLock.StableIds)[0] = "hack";
        Action mutateLockDisplayOrder = () => ((IList<string>)snapshot.OfferLock.DisplayOrder)[0] = "hack";
        Action mutateHistory = () => ((IList<AutosaveSnapshot>)service.StateOwner.GetAutosaveHistory("reward-ctx-03")).Clear();

        mutateCandidates.Should().Throw<NotSupportedException>();
        clearCandidates.Should().Throw<NotSupportedException>();
        mutateDisplayOrder.Should().Throw<NotSupportedException>();
        mutateStableIds.Should().Throw<NotSupportedException>();
        mutateLockStableIds.Should().Throw<NotSupportedException>();
        mutateLockDisplayOrder.Should().Throw<NotSupportedException>();
        mutateHistory.Should().Throw<NotSupportedException>();
        enter.Snapshot!.Candidates[0].OfferItemId.Should().Be("offer-alpha");
    }

    [Fact]
    public void ShouldCommitSingleWritebackAndEmitSelectedEvent_WhenConfirmingValidUnsettledOffer()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-04",
            "reward-ctx-04",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            encounterType: "combat",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);

        var confirm = service.Confirm("reward-ctx-04", selectedIndex: 1, timestampUtc: BaseTimestamp.AddSeconds(2));

        confirm.IsSuccess.Should().BeTrue();
        confirm.WritebackCommitted.Should().BeTrue();
        confirm.CardGranted.Should().BeTrue();
        confirm.ErrorCode.Should().BeNull();
        confirm.TargetRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        confirm.Snapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Claimed);
        confirm.Snapshot.SelectedIndex.Should().Be(1);
        confirm.Snapshot.SelectedOfferItemId.Should().Be("offer-beta");
        confirm.Snapshot.SelectedCardId.Should().Be("card-guard");
        confirm.Snapshot.CommittedWritebackCount.Should().Be(1);
        confirm.Snapshot.AutosaveWriteCount.Should().Be(2);

        confirm.SelectedEvent.Should().NotBeNull();
        confirm.SelectedEvent!.SelectedId.Should().Be("offer-beta");
        confirm.SelectedEvent.SelectedIndex.Should().Be(1);
        confirm.SkippedEvent.Should().BeNull();

        confirm.AutosaveWritten.Should().NotBeNull();
        confirm.AutosaveWritten!.SavePointId.Should().Be("reward_settled:reward-ctx-04");
        service.StateOwner.GetAutosaveHistory("reward-ctx-04").Should().HaveCount(2);
    }

    [Fact]
    public void ShouldRejectFollowUpConfirmAndSkipWithZeroExtraWriteback_WhenAlreadyClaimed()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-05",
            "reward-ctx-05",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);

        var firstConfirm = service.Confirm("reward-ctx-05", selectedIndex: 0, timestampUtc: BaseTimestamp.AddSeconds(1));
        var secondConfirm = service.Confirm("reward-ctx-05", selectedIndex: 2, timestampUtc: BaseTimestamp.AddSeconds(2));
        var followUpSkip = service.Skip("reward-ctx-05", priorHighlightedIndex: 2, timestampUtc: BaseTimestamp.AddSeconds(3));

        firstConfirm.IsSuccess.Should().BeTrue();
        secondConfirm.IsSuccess.Should().BeFalse();
        secondConfirm.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        secondConfirm.WritebackCommitted.Should().BeFalse();
        secondConfirm.CardGranted.Should().BeFalse();
        secondConfirm.SelectedEvent.Should().BeNull();
        secondConfirm.AutosaveWritten.Should().BeNull();

        followUpSkip.IsSuccess.Should().BeFalse();
        followUpSkip.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        followUpSkip.WritebackCommitted.Should().BeFalse();
        followUpSkip.SkippedEvent.Should().BeNull();
        followUpSkip.AutosaveWritten.Should().BeNull();

        var latest = service.GetPresentationSnapshot("reward-ctx-05")!;
        latest.SettlementStatus.Should().Be(RewardSettlementStatus.Claimed);
        latest.SelectedIndex.Should().Be(0);
        latest.SelectedCardId.Should().Be("card-slash");
        latest.CommittedWritebackCount.Should().Be(1);
        latest.AutosaveWriteCount.Should().Be(2);
        latest.LastRejectionCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
    }

    [Fact]
    public void ShouldRejectMissingSelectionAndOutOfRangeIndexWithZeroMutation_WhenConfirmingInvalidInput()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-06",
            "reward-ctx-06",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);

        var missing = service.Confirm("reward-ctx-06", selectedIndex: null);
        var negative = service.Confirm("reward-ctx-06", selectedIndex: -1);
        var overflow = service.Confirm("reward-ctx-06", selectedIndex: 99);

        missing.IsSuccess.Should().BeFalse();
        missing.ErrorCode.Should().Be(RewardCommandErrorCodes.MissingSelection);
        missing.WritebackCommitted.Should().BeFalse();

        negative.IsSuccess.Should().BeFalse();
        negative.ErrorCode.Should().Be(RewardCommandErrorCodes.IndexOutOfRange);
        negative.WritebackCommitted.Should().BeFalse();

        overflow.IsSuccess.Should().BeFalse();
        overflow.ErrorCode.Should().Be(RewardCommandErrorCodes.IndexOutOfRange);
        overflow.WritebackCommitted.Should().BeFalse();

        var snapshot = service.GetPresentationSnapshot("reward-ctx-06")!;
        snapshot.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        snapshot.SelectedIndex.Should().BeNull();
        snapshot.CommittedWritebackCount.Should().Be(0);
        snapshot.AutosaveWriteCount.Should().Be(1);
        snapshot.LastRejectionCode.Should().Be(RewardCommandErrorCodes.IndexOutOfRange);
    }

    [Fact]
    public void ShouldRejectUnknownContextAndInvalidEnterInputs_WhenPreconditionsFail()
    {
        var service = new RewardProductionCommandService();
        var candidates = BuildStandardCandidates();
        var provenance = BuildStandardProvenance();

        var badRun = service.EnterAndLockOffers("  ", "ctx-bad", candidates, provenance);
        var badCtx = service.EnterAndLockOffers("run-x", "", candidates, provenance);
        var emptyCandidates = service.EnterAndLockOffers("run-x", "ctx-empty", Array.Empty<OfferItem>(), provenance);
        var dupCandidates = service.EnterAndLockOffers(
            "run-x",
            "ctx-dup",
            [
                new OfferItem("same-id", "card-a", CardForm.Base, null, "common"),
                new OfferItem("same-id", "card-b", CardForm.Base, null, "common"),
            ],
            provenance);
        var badStream = service.EnterAndLockOffers(
            "run-x",
            "ctx-stream",
            candidates,
            new OfferProvenance(OfferSourceType.Reward, "pool-1", 1, 1, "n1", 1, "unknown_stream", 0));
        var badPos = service.EnterAndLockOffers(
            "run-x",
            "ctx-pos",
            candidates,
            BuildStandardProvenance(streamPosition: -1));

        var missingConfirm = service.Confirm("does-not-exist", 0);
        var missingSkip = service.Skip("does-not-exist");
        var missingRoute = service.ResolveRouteReturn("does-not-exist");

        badRun.IsSuccess.Should().BeFalse();
        badRun.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidRunId);
        badCtx.IsSuccess.Should().BeFalse();
        badCtx.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidContextId);
        emptyCandidates.IsSuccess.Should().BeFalse();
        emptyCandidates.ErrorCode.Should().Be(RewardCommandErrorCodes.EmptyCandidates);
        dupCandidates.IsSuccess.Should().BeFalse();
        dupCandidates.ErrorCode.Should().Be(RewardCommandErrorCodes.EmptyCandidates);
        badStream.IsSuccess.Should().BeFalse();
        badStream.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidProvenance);
        badPos.IsSuccess.Should().BeFalse();
        badPos.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidProvenance);

        missingConfirm.ErrorCode.Should().Be(RewardCommandErrorCodes.ContextNotFound);
        missingSkip.ErrorCode.Should().Be(RewardCommandErrorCodes.ContextNotFound);
        missingRoute.ErrorCode.Should().Be(RewardCommandErrorCodes.ContextNotFound);

        service.GetPresentationSnapshot("ctx-bad").Should().BeNull();
        service.GetPresentationSnapshot("ctx-empty").Should().BeNull();
        service.GetPresentationSnapshot("ctx-stream").Should().BeNull();
    }

    [Fact]
    public void ShouldCommitSingleSkippedWritebackWithZeroCardGrant_WhenSkippingUnsettledWithAnyHighlightState()
    {
        var service = new RewardProductionCommandService();
        int?[] highlightVariants = [null, 1, 99];

        for (var i = 0; i < highlightVariants.Length; i++)
        {
            var ctxId = $"reward-skip-ctx-{i}";
            service.EnterAndLockOffers(
                "run-07",
                ctxId,
                BuildStandardCandidates(),
                BuildStandardProvenance(streamPosition: 30 + i),
                timestampUtc: BaseTimestamp);

            var skip = service.Skip(ctxId, priorHighlightedIndex: highlightVariants[i], timestampUtc: BaseTimestamp.AddSeconds(2));

            skip.IsSuccess.Should().BeTrue();
            skip.WritebackCommitted.Should().BeTrue();
            skip.CardGranted.Should().BeFalse();
            skip.TargetRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
            skip.SelectedEvent.Should().BeNull();
            skip.SkippedEvent.Should().NotBeNull();
            skip.SkippedEvent!.OfferContextId.Should().Be(ctxId);
            skip.AutosaveWritten.Should().NotBeNull();
            skip.AutosaveWritten!.SavePointId.Should().Be($"reward_settled:{ctxId}");

            skip.Snapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Skipped);
            skip.Snapshot.SelectedIndex.Should().BeNull();
            skip.Snapshot.SelectedOfferItemId.Should().BeNull();
            skip.Snapshot.SelectedCardId.Should().BeNull();
            skip.Snapshot.CommittedWritebackCount.Should().Be(1);
            skip.Snapshot.AutosaveWriteCount.Should().Be(2);
        }
    }

    [Fact]
    public void ShouldRejectDuplicateSkipAndFollowUpConfirm_WhenAlreadySkipped()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-08",
            "reward-ctx-08",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);

        var firstSkip = service.Skip("reward-ctx-08", priorHighlightedIndex: 0, timestampUtc: BaseTimestamp.AddSeconds(1));
        var secondSkip = service.Skip("reward-ctx-08", priorHighlightedIndex: null, timestampUtc: BaseTimestamp.AddSeconds(2));
        var followUpConfirm = service.Confirm("reward-ctx-08", selectedIndex: 0, timestampUtc: BaseTimestamp.AddSeconds(3));

        firstSkip.IsSuccess.Should().BeTrue();
        secondSkip.IsSuccess.Should().BeFalse();
        secondSkip.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        secondSkip.WritebackCommitted.Should().BeFalse();
        secondSkip.AutosaveWritten.Should().BeNull();

        followUpConfirm.IsSuccess.Should().BeFalse();
        followUpConfirm.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
        followUpConfirm.WritebackCommitted.Should().BeFalse();
        followUpConfirm.CardGranted.Should().BeFalse();
        followUpConfirm.AutosaveWritten.Should().BeNull();

        var snapshot = service.GetPresentationSnapshot("reward-ctx-08")!;
        snapshot.SettlementStatus.Should().Be(RewardSettlementStatus.Skipped);
        snapshot.SelectedCardId.Should().BeNull();
        snapshot.CommittedWritebackCount.Should().Be(1);
        snapshot.AutosaveWriteCount.Should().Be(2);
    }

    [Fact]
    public void ShouldBlockUnsettledRouteTransitionAndAllowUncommittedPreview_WhenResolvingRouteReturn()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-09",
            "reward-ctx-09",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);

        var preview = service.ResolveRouteReturn("reward-ctx-09", uncommittedPreview: true);
        var blocked = service.ResolveRouteReturn("reward-ctx-09", uncommittedPreview: false);

        preview.IsSuccess.Should().BeTrue();
        preview.IsUncommittedPreview.Should().BeTrue();
        preview.TransitionCommitted.Should().BeFalse();
        preview.TotalTransitions.Should().Be(0);
        preview.NextRoute.Should().Be(RewardRouteOwnershipService.RewardRoute);

        blocked.IsSuccess.Should().BeFalse();
        blocked.ErrorCode.Should().Be(RewardCommandErrorCodes.UnsettledRouteTransitionBlocked);
        blocked.TransitionCommitted.Should().BeFalse();
        blocked.TotalTransitions.Should().Be(0);
        blocked.NextRoute.Should().Be(RewardRouteOwnershipService.RewardRoute);

        var snapshot = service.GetPresentationSnapshot("reward-ctx-09")!;
        snapshot.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        snapshot.RouteTransitionCount.Should().Be(0);
        snapshot.AutosaveWriteCount.Should().Be(1);
    }

    [Fact]
    public void ShouldResolveIdempotentSingleTransitionToMapOrBossSettlement_WhenContextIsSettled()
    {
        var service = new RewardProductionCommandService();

        // Ordinary combat encounter -> Map
        service.EnterAndLockOffers(
            "run-10",
            "reward-normal-10",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            encounterType: "combat",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);
        service.Confirm("reward-normal-10", 0, BaseTimestamp.AddSeconds(1)).IsSuccess.Should().BeTrue();

        var firstNormalReturn = service.ResolveRouteReturn("reward-normal-10");
        var repeatNormalReturn = service.ResolveRouteReturn("reward-normal-10");

        firstNormalReturn.IsSuccess.Should().BeTrue();
        firstNormalReturn.TransitionCommitted.Should().BeTrue();
        firstNormalReturn.AlreadyTransitioned.Should().BeFalse();
        firstNormalReturn.TotalTransitions.Should().Be(1);
        firstNormalReturn.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);

        repeatNormalReturn.IsSuccess.Should().BeTrue();
        repeatNormalReturn.TransitionCommitted.Should().BeFalse();
        repeatNormalReturn.AlreadyTransitioned.Should().BeTrue();
        repeatNormalReturn.TotalTransitions.Should().Be(1);
        repeatNormalReturn.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);

        // Boss encounter -> Settlement
        service.EnterAndLockOffers(
            "run-10",
            "reward-boss-10",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 45),
            encounterType: "combat",
            isBossEncounter: true,
            timestampUtc: BaseTimestamp);
        service.Skip("reward-boss-10", timestampUtc: BaseTimestamp.AddSeconds(1)).IsSuccess.Should().BeTrue();

        var firstBossReturn = service.ResolveRouteReturn("reward-boss-10");
        var repeatBossReturn = service.ResolveRouteReturn("reward-boss-10");

        firstBossReturn.IsSuccess.Should().BeTrue();
        firstBossReturn.TransitionCommitted.Should().BeTrue();
        firstBossReturn.TotalTransitions.Should().Be(1);
        firstBossReturn.NextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);

        repeatBossReturn.IsSuccess.Should().BeTrue();
        repeatBossReturn.TransitionCommitted.Should().BeFalse();
        repeatBossReturn.AlreadyTransitioned.Should().BeTrue();
        repeatBossReturn.TotalTransitions.Should().Be(1);
        repeatBossReturn.NextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);
    }

    [Fact]
    public void ShouldRestoreUnsettledAndSettledSnapshotsIdentically_WhenValidatingValidContinueAutosave()
    {
        var producer = new RewardProductionCommandService();
        var enter = producer.EnterAndLockOffers(
            "run-11",
            "reward-ctx-11",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 55),
            timestampUtc: BaseTimestamp);
        var boundary1Save = enter.AutosaveWritten!;

        // Restore Boundary-1 (unsettled) into a fresh owner -> 0 resampling, 0 extra autosave write.
        var consumerUnsettled = new RewardProductionCommandService();
        var restoredUnsettled = consumerUnsettled.ValidateAndRestoreContinue(boundary1Save);

        restoredUnsettled.ContinueAllowed.Should().BeTrue();
        restoredUnsettled.FailureCategory.Should().Be(RewardContinueFailureCategory.None);
        restoredUnsettled.GateDecision.ContinueAvailable.Should().BeTrue();
        restoredUnsettled.GateDecision.EnterGameAllowed.Should().BeTrue();
        restoredUnsettled.LoadValidation.ContinueAllowed.Should().BeTrue();
        restoredUnsettled.RecoveryOptions.Should().BeEmpty();
        restoredUnsettled.RestoredSnapshot.Should().NotBeNull();
        restoredUnsettled.RestoredSnapshot!.DisplayOrder.Should().Equal(enter.Snapshot!.DisplayOrder);
        restoredUnsettled.RestoredSnapshot.StableIds.Should().Equal(enter.Snapshot.StableIds);
        restoredUnsettled.RestoredSnapshot.SettlementStatus.Should().Be(RewardSettlementStatus.Unsettled);
        restoredUnsettled.RestoredSnapshot.Provenance.StreamPosition.Should().Be(55);
        restoredUnsettled.RestoredSnapshot.AutosaveWriteCount.Should().Be(1);

        // Settle on original producer and restore Boundary-2 (claimed) into another fresh owner.
        var confirm = producer.Confirm("reward-ctx-11", selectedIndex: 2, timestampUtc: BaseTimestamp.AddSeconds(3));
        var boundary2Save = confirm.AutosaveWritten!;
        var consumerSettled = new RewardProductionCommandService();
        var restoredSettled = consumerSettled.ValidateAndRestoreContinue(boundary2Save);

        restoredSettled.ContinueAllowed.Should().BeTrue();
        restoredSettled.RestoredSnapshot!.SettlementStatus.Should().Be(RewardSettlementStatus.Claimed);
        restoredSettled.RestoredSnapshot.SelectedIndex.Should().Be(2);
        restoredSettled.RestoredSnapshot.SelectedCardId.Should().Be("card-fury");
        restoredSettled.RestoredSnapshot.CommittedWritebackCount.Should().Be(1);
        restoredSettled.RestoredSnapshot.AutosaveWriteCount.Should().Be(2);

        // Confirming again after restore must reject deterministically.
        var postRestoreDuplicate = consumerSettled.Confirm("reward-ctx-11", selectedIndex: 0);
        postRestoreDuplicate.IsSuccess.Should().BeFalse();
        postRestoreDuplicate.ErrorCode.Should().Be(RewardCommandErrorCodes.AlreadySettled);
    }

    [Fact]
    public void ShouldBlockCorruptVersionIncompatibleAndValidationFailedSaves_WhenValidatingInvalidContinueAutosave()
    {
        var producer = new RewardProductionCommandService();
        var enter = producer.EnterAndLockOffers(
            "run-12",
            "reward-ctx-12",
            BuildStandardCandidates(),
            BuildStandardProvenance(),
            timestampUtc: BaseTimestamp);
        var validSave = enter.AutosaveWritten!;

        var validator = new RewardProductionCommandService();

        var corruptNull = validator.ValidateAndRestoreContinue(null);
        var corruptJson = validator.ValidateAndRestoreContinue(validSave with { StateJson = "{not-valid-json" });
        var incompatibleVersion = validator.ValidateAndRestoreContinue(
            validSave with { SchemaVersion = "newrouge.reward-state.v999" });
        var wrongSavePoint = validator.ValidateAndRestoreContinue(
            validSave with { SavePointId = "reward_settled:reward-ctx-12" });
        var mismatchedRunId = validator.ValidateAndRestoreContinue(
            validSave with { RunId = "other-run" });

        corruptNull.ContinueAllowed.Should().BeFalse();
        corruptNull.FailureCategory.Should().Be(RewardContinueFailureCategory.Corrupt);
        corruptNull.ErrorCode.Should().Be(RewardCommandErrorCodes.CorruptSave);
        corruptNull.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");
        corruptNull.GateDecision.EnterGameAllowed.Should().BeFalse();
        corruptNull.LoadValidation.ContinueAllowed.Should().BeFalse();

        corruptJson.ContinueAllowed.Should().BeFalse();
        corruptJson.FailureCategory.Should().Be(RewardContinueFailureCategory.Corrupt);
        corruptJson.ErrorCode.Should().Be(RewardCommandErrorCodes.CorruptSave);
        corruptJson.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        incompatibleVersion.ContinueAllowed.Should().BeFalse();
        incompatibleVersion.FailureCategory.Should().Be(RewardContinueFailureCategory.VersionIncompatible);
        incompatibleVersion.ErrorCode.Should().Be(RewardCommandErrorCodes.VersionIncompatibleSave);
        incompatibleVersion.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        wrongSavePoint.ContinueAllowed.Should().BeFalse();
        wrongSavePoint.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        wrongSavePoint.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);
        wrongSavePoint.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        mismatchedRunId.ContinueAllowed.Should().BeFalse();
        mismatchedRunId.FailureCategory.Should().Be(RewardContinueFailureCategory.ValidationFailed);
        mismatchedRunId.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);
        mismatchedRunId.RecoveryOptions.Should().Equal("ReturnToTitle", "StartNewRun");

        // None of the blocked attempts should pollute the validator's state owner.
        validator.GetPresentationSnapshot("reward-ctx-12").Should().BeNull();
    }

    [Fact]
    public void ShouldPreserveBclPurityAndExposeZeroTestOrCancelMethods_WhenInspectingRewardProductionAssembly()
    {
        var assembly = typeof(RewardProductionCommandService).Assembly;
        var referencedAssemblies = assembly.GetReferencedAssemblies().Select(a => a.Name ?? string.Empty).ToArray();

        referencedAssemblies.Should().NotContain(name => name.Contains("Godot", StringComparison.OrdinalIgnoreCase));

        var inspectedTypes = new[]
        {
            typeof(RewardProductionCommandService),
            typeof(RewardProductionStateOwner),
            typeof(RewardPresentationSnapshot),
        };

        foreach (var inspectedType in inspectedTypes)
        {
            var publicMethods = inspectedType.GetMethods(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static);
            publicMethods.Should().NotContain(
                m => m.Name.Contains("ForTest", StringComparison.OrdinalIgnoreCase),
                $"production type {inspectedType.Name} must not expose *ForTest methods");
            publicMethods.Should().NotContain(
                m => m.Name.Contains("Cancel", StringComparison.OrdinalIgnoreCase),
                $"production type {inspectedType.Name} must not expose destructive Cancel commands");
        }
    }

    [Fact]
    public void ShouldPreserveExactStableIdsAndDeterministicOrder_WhenRestoringAndReEnteringAcrossOwners()
    {
        var firstOwner = new RewardProductionCommandService();
        var enter = firstOwner.EnterAndLockOffers(
            "run-14",
            "reward-ctx-14",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 88),
            timestampUtc: BaseTimestamp);

        var secondOwner = new RewardProductionCommandService();
        var restore = secondOwner.ValidateAndRestoreContinue(enter.AutosaveWritten!);
        restore.ContinueAllowed.Should().BeTrue();

        var reEntryAfterRestore = secondOwner.EnterAndLockOffers(
            "run-14",
            "reward-ctx-14",
            BuildStandardCandidates().Reverse().ToArray(),
            BuildStandardProvenance(streamPosition: 999),
            timestampUtc: BaseTimestamp.AddMinutes(1));

        reEntryAfterRestore.IsSuccess.Should().BeTrue();
        reEntryAfterRestore.IsReEntry.Should().BeTrue();
        reEntryAfterRestore.LockedEvent.Should().BeNull();
        reEntryAfterRestore.AutosaveWritten.Should().BeNull();
        reEntryAfterRestore.Snapshot!.DisplayOrder.Should().Equal("offer-alpha", "offer-beta", "offer-gamma");
        reEntryAfterRestore.Snapshot.StableIds.Should().Equal(enter.Snapshot!.StableIds);
        reEntryAfterRestore.Snapshot.Provenance.StreamPosition.Should().Be(88);
    }

    [Fact]
    public void ShouldNotIncrementRouteTransitionCount_WhenPreviewingSettledRouteReturn()
    {
        var service = new RewardProductionCommandService();
        service.EnterAndLockOffers(
            "run-15",
            "reward-ctx-15",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 60),
            encounterType: "combat",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);
        service.Confirm("reward-ctx-15", selectedIndex: 0, timestampUtc: BaseTimestamp.AddSeconds(1)).IsSuccess.Should().BeTrue();

        var previewBeforeCommit = service.ResolveRouteReturn("reward-ctx-15", uncommittedPreview: true);
        previewBeforeCommit.IsSuccess.Should().BeTrue();
        previewBeforeCommit.IsUncommittedPreview.Should().BeTrue();
        previewBeforeCommit.TransitionCommitted.Should().BeFalse();
        previewBeforeCommit.AlreadyTransitioned.Should().BeFalse();
        previewBeforeCommit.TotalTransitions.Should().Be(0);
        previewBeforeCommit.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        service.GetPresentationSnapshot("reward-ctx-15")!.RouteTransitionCount.Should().Be(0);

        var committed = service.ResolveRouteReturn("reward-ctx-15", uncommittedPreview: false);
        committed.IsSuccess.Should().BeTrue();
        committed.TransitionCommitted.Should().BeTrue();
        committed.AlreadyTransitioned.Should().BeFalse();
        committed.TotalTransitions.Should().Be(1);
        committed.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);

        var previewAfterCommit = service.ResolveRouteReturn("reward-ctx-15", uncommittedPreview: true);
        previewAfterCommit.IsSuccess.Should().BeTrue();
        previewAfterCommit.IsUncommittedPreview.Should().BeTrue();
        previewAfterCommit.TransitionCommitted.Should().BeFalse();
        previewAfterCommit.AlreadyTransitioned.Should().BeTrue();
        previewAfterCommit.TotalTransitions.Should().Be(1);
        previewAfterCommit.NextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        service.GetPresentationSnapshot("reward-ctx-15")!.RouteTransitionCount.Should().Be(1);
    }

    [Fact]
    public void ShouldRejectCrossRunReEntryAndMalformedOfferLock_WhenEnteringRewardContext()
    {
        var service = new RewardProductionCommandService();
        var enter = service.EnterAndLockOffers(
            "run-16-a",
            "reward-ctx-16",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 61),
            timestampUtc: BaseTimestamp);
        enter.IsSuccess.Should().BeTrue();

        var crossRun = service.EnterAndLockOffers(
            "run-16-b",
            "reward-ctx-16",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 61),
            timestampUtc: BaseTimestamp.AddSeconds(1));
        crossRun.IsSuccess.Should().BeFalse();
        crossRun.IsReEntry.Should().BeFalse();
        crossRun.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidRunId);
        crossRun.Snapshot.Should().BeNull();
        crossRun.AutosaveWritten.Should().BeNull();

        var preserved = service.GetPresentationSnapshot("reward-ctx-16")!;
        preserved.RunId.Should().Be("run-16-a");
        preserved.AutosaveWriteCount.Should().Be(1);
        preserved.LastRejectionCode.Should().BeNull();

        var sharedOfferService = new DeterministicOfferService();
        sharedOfferService.LockOffer(
            "reward-ctx-16-badlock",
            [new OfferItem("wrong-order-id", "card-mismatch", CardForm.Base, null, "common")],
            BuildStandardProvenance(streamPosition: 62));

        var malformedService = new RewardProductionCommandService(
            new RewardProductionStateOwner(sharedOfferService));
        var badLock = malformedService.EnterAndLockOffers(
            "run-16-c",
            "reward-ctx-16-badlock",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 62),
            timestampUtc: BaseTimestamp);
        badLock.IsSuccess.Should().BeFalse();
        badLock.ErrorCode.Should().Be(RewardCommandErrorCodes.EmptyCandidates);
        malformedService.GetPresentationSnapshot("reward-ctx-16-badlock").Should().BeNull();
    }

    [Fact]
    public void ShouldEnforceEncounterTypeWhitelistAndBossRouting_WhenEnteringAndSettlingReward()
    {
        var service = new RewardProductionCommandService();

        foreach (var rejectedType in new[] { "", "   ", "shop", "rest", "treasure" })
        {
            var rejected = service.EnterAndLockOffers(
                "run-17",
                $"reward-bad-{rejectedType.Trim()}",
                BuildStandardCandidates(),
                BuildStandardProvenance(streamPosition: 70),
                encounterType: rejectedType,
                timestampUtc: BaseTimestamp);
            rejected.IsSuccess.Should().BeFalse();
            rejected.ErrorCode.Should().Be(RewardCommandErrorCodes.InvalidEncounterType);
            service.GetPresentationSnapshot($"reward-bad-{rejectedType.Trim()}").Should().BeNull();
        }

        foreach (var mapType in new[] { "normal", "elite", "event" })
        {
            var ctx = $"reward-map-{mapType}";
            var entered = service.EnterAndLockOffers(
                "run-17",
                ctx,
                BuildStandardCandidates(),
                BuildStandardProvenance(streamPosition: 71),
                encounterType: mapType,
                isBossEncounter: false,
                timestampUtc: BaseTimestamp);
            entered.IsSuccess.Should().BeTrue();
            entered.Snapshot!.IsBossEncounter.Should().BeFalse();
            var confirm = service.Confirm(ctx, 0, BaseTimestamp.AddSeconds(1));
            confirm.IsSuccess.Should().BeTrue();
            confirm.TargetRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
            confirm.Snapshot!.ResolvedNextRoute.Should().Be(RewardRouteOwnershipService.MapRoute);
        }

        var bossEnter = service.EnterAndLockOffers(
            "run-17",
            "reward-boss-string",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 72),
            encounterType: "Boss",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);
        bossEnter.IsSuccess.Should().BeTrue();
        bossEnter.Snapshot!.EncounterType.Should().Be("boss");
        bossEnter.Snapshot.IsBossEncounter.Should().BeTrue();

        var bossSkip = service.Skip("reward-boss-string", timestampUtc: BaseTimestamp.AddSeconds(1));
        bossSkip.IsSuccess.Should().BeTrue();
        bossSkip.TargetRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);
        bossSkip.Snapshot!.ResolvedNextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);

        var bossPreview = service.ResolveRouteReturn("reward-boss-string", uncommittedPreview: true);
        bossPreview.IsSuccess.Should().BeTrue();
        bossPreview.TransitionCommitted.Should().BeFalse();
        bossPreview.TotalTransitions.Should().Be(0);
        bossPreview.NextRoute.Should().Be(RewardProductionStateOwner.BossSettlementRoute);
    }

    [Fact]
    public void ShouldRejectTamperedPersistedFieldsAndCrossRunOverwrite_WhenValidatingContinueAutosave()
    {
        var producer = new RewardProductionCommandService();
        var enter = producer.EnterAndLockOffers(
            "run-18",
            "reward-ctx-18",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 80),
            encounterType: "combat",
            isBossEncounter: false,
            timestampUtc: BaseTimestamp);
        var boundary1 = enter.AutosaveWritten!;
        var confirm = producer.Confirm("reward-ctx-18", selectedIndex: 1, timestampUtc: BaseTimestamp.AddSeconds(2));
        var boundary2 = confirm.AutosaveWritten!;

        var validator = new RewardProductionCommandService();

        // 1. Untrimmed RunId / OfferContextId in StateJson must fail closed.
        var untrimmedRunJson = MutateJsonObject(boundary1.StateJson, obj => obj["runId"] = " run-18 ");
        var untrimmedRunRes = validator.ValidateAndRestoreContinue(
            boundary1 with { RunId = " run-18 ", StateJson = untrimmedRunJson });
        untrimmedRunRes.ContinueAllowed.Should().BeFalse();
        untrimmedRunRes.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        var untrimmedCtxJson = MutateJsonObject(boundary1.StateJson, obj => obj["offerContextId"] = " reward-ctx-18 ");
        var untrimmedCtxRes = validator.ValidateAndRestoreContinue(
            boundary1 with { SavePointId = "reward_lock: reward-ctx-18 ", StateJson = untrimmedCtxJson });
        untrimmedCtxRes.ContinueAllowed.Should().BeFalse();
        untrimmedCtxRes.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        // 2. Tampering candidate CardId while keeping old StableIds must fail deterministic recomputation.
        var tamperedCardJson = MutateJsonObject(
            boundary1.StateJson,
            obj => obj["candidates"]!.AsArray()[0]!.AsObject()["cardId"] = "card-hacked");
        var tamperedCardRes = validator.ValidateAndRestoreContinue(boundary1 with { StateJson = tamperedCardJson });
        tamperedCardRes.ContinueAllowed.Should().BeFalse();
        tamperedCardRes.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        // 3. Tampering AutosaveWriteCount, EncounterType, or ResolvedNextRoute must fail closed.
        var tamperedWriteCountJson = MutateJsonObject(boundary1.StateJson, obj => obj["autosaveWriteCount"] = 2);
        validator.ValidateAndRestoreContinue(boundary1 with { StateJson = tamperedWriteCountJson })
            .ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        var tamperedEncounterJson = MutateJsonObject(boundary1.StateJson, obj => obj["encounterType"] = "shop");
        validator.ValidateAndRestoreContinue(boundary1 with { StateJson = tamperedEncounterJson })
            .ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        var tamperedRouteJson = MutateJsonObject(boundary2.StateJson, obj => obj["resolvedNextRoute"] = "Settlement");
        validator.ValidateAndRestoreContinue(boundary2 with { StateJson = tamperedRouteJson })
            .ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        var tamperedSettledCountJson = MutateJsonObject(boundary2.StateJson, obj => obj["autosaveWriteCount"] = 1);
        validator.ValidateAndRestoreContinue(boundary2 with { StateJson = tamperedSettledCountJson })
            .ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);

        // 4. Restoring a valid save whose contextId collides with a live context from another RunId must fail closed.
        validator.EnterAndLockOffers(
            "run-live-owner",
            "reward-ctx-18",
            BuildStandardCandidates(),
            BuildStandardProvenance(streamPosition: 81),
            timestampUtc: BaseTimestamp).IsSuccess.Should().BeTrue();
        var crossRunRestore = validator.ValidateAndRestoreContinue(boundary1);
        crossRunRestore.ContinueAllowed.Should().BeFalse();
        crossRunRestore.ErrorCode.Should().Be(RewardCommandErrorCodes.ValidationFailedSave);
        validator.GetPresentationSnapshot("reward-ctx-18")!.RunId.Should().Be("run-live-owner");
    }

    private static string MutateJsonObject(string json, Action<JsonObject> mutator)
    {
        var obj = JsonNode.Parse(json)!.AsObject();
        mutator(obj);
        return obj.ToJsonString();
    }
}
