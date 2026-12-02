// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 hasaryo
//
// This file is part of Dynamic Helmet Hair and is licensed under the
// GNU General Public License v3.0 or later with the CommonLibSSE-NG
// Modding Exception. See LICENSE.txt and EXCEPTIONS.md for details.

#pragma once

#include <cstdint>
#include <string_view>

namespace DynamicHelmetHair::Settings
{
	void Load();
	bool ReloadFromMCM();
	void ApplyFSMPConfigCompatibility();

	[[nodiscard]] bool         IsEnabled() noexcept;
	void                       SetEnabled(bool a_enabled) noexcept;
	[[nodiscard]] bool         IsEnableNPCs() noexcept;
	void                       SetEnableNPCs(bool a_enabled) noexcept;
	[[nodiscard]] bool         IsFollowersOnly() noexcept;
	void                       SetFollowersOnly(bool a_followersOnly) noexcept;
	[[nodiscard]] float        GetMaxNPCDistance() noexcept;
	[[nodiscard]] float        GetPushMargin() noexcept;
	[[nodiscard]] float        GetSmpPushMargin() noexcept;
	[[nodiscard]] float        GetRimFeatherHeight() noexcept;
	[[nodiscard]] float        GetRimSlopeFactor() noexcept;
	[[nodiscard]] std::int32_t GetHoodHairMode() noexcept;
	[[nodiscard]] float        GetHoodDrapeThresholdZ() noexcept;
	[[nodiscard]] float        GetHoodCutBottomOffsetZ() noexcept;
	[[nodiscard]] float        GetHoodCutBackOffsetY() noexcept;
	[[nodiscard]] float        GetHoodCutBackOffsetZ() noexcept;
	[[nodiscard]] float        GetHoodCutFarBackOffsetY() noexcept;
	[[nodiscard]] bool         MatchesForceHideHair(std::string_view a_name, std::string_view a_editorID);
	[[nodiscard]] bool         MatchesForceShowHair(std::string_view a_name, std::string_view a_editorID);
	[[nodiscard]] bool         IsDebugLogging() noexcept;
	[[nodiscard]] bool         IsFixFSMPHairPhysics() noexcept;
}
