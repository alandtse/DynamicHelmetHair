// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 hasaryo
//
// This file is part of Dynamic Helmet Hair and is licensed under the
// GNU General Public License v3.0 or later with the CommonLibSSE-NG
// Modding Exception. See LICENSE.txt and EXCEPTIONS.md for details.

#pragma once

namespace DynamicHelmetHair
{
	class HeadgearInspector final :
		public RE::BSTEventSink<RE::TESEquipEvent>,
		public RE::BSTEventSink<SKSE::NiNodeUpdateEvent>,
		public RE::BSTEventSink<RE::MenuOpenCloseEvent>,
		public RE::BSTEventSink<RE::TESObjectLoadedEvent>,
		public RE::BSTEventSink<RE::TESDeathEvent>
	{
	public:
		static HeadgearInspector* GetSingleton();
		static void               Register();
		static void               OnPostLoadGame();
		static void               OnNewGame();
		static void               SetModEnabled(bool a_enabled);
		static void               SetEnableNPCs(bool a_enabled);
		static void               SetFollowersOnly(bool a_followersOnly);
		static void               RefreshAllActiveActors();
		static void               OnPlayerUpdateTick(RE::PlayerCharacter* a_player);
		static void               OnPlayerItemEquippedSync(RE::PlayerCharacter* a_player);
		static void               OnNPC3DAttached(RE::Character* a_npc);
		static void               OnNPCItemEquipped(RE::Character* a_npc);
		static void               OnActor3DDetaching(RE::FormID a_actorID);

		[[nodiscard]] static bool IsSmpProbeActive() noexcept;
		static void               OnFaceGenOnVisibleForProbe(RE::BSFaceGenNiNode* a_faceNode);

		RE::BSEventNotifyControl ProcessEvent(
			const RE::TESEquipEvent*               a_event,
			RE::BSTEventSource<RE::TESEquipEvent>* a_eventSource) override;

		RE::BSEventNotifyControl ProcessEvent(
			const SKSE::NiNodeUpdateEvent*               a_event,
			RE::BSTEventSource<SKSE::NiNodeUpdateEvent>* a_eventSource) override;

		RE::BSEventNotifyControl ProcessEvent(
			const RE::MenuOpenCloseEvent*               a_event,
			RE::BSTEventSource<RE::MenuOpenCloseEvent>* a_eventSource) override;

		RE::BSEventNotifyControl ProcessEvent(
			const RE::TESObjectLoadedEvent*               a_event,
			RE::BSTEventSource<RE::TESObjectLoadedEvent>* a_eventSource) override;

		RE::BSEventNotifyControl ProcessEvent(
			const RE::TESDeathEvent*               a_event,
			RE::BSTEventSource<RE::TESDeathEvent>* a_eventSource) override;

	private:
		HeadgearInspector() = default;
		~HeadgearInspector() override = default;
		HeadgearInspector(const HeadgearInspector&) = delete;
		HeadgearInspector(HeadgearInspector&&) = delete;
		HeadgearInspector& operator=(const HeadgearInspector&) = delete;
		HeadgearInspector& operator=(HeadgearInspector&&) = delete;

		static void SchedulePlayerUpdate(const char* a_reason, bool a_clearCache = false);
		static void UpdateActorHeadgear(RE::Actor* a_actor, const char* a_reason, bool a_fromRetry = false);
		static void CheckHairPartitionsOnly(RE::Actor* a_actor, const char* a_reason);
	};
}
