/*
 * Project frontend additions for the vendored MiniCPP v1.1 amongNurse model.
 *
 * The upstream snapshot and commit are recorded in ../../../UPSTREAM.md.  This
 * header was added by the SequenceConstraint project after that clean import;
 * it is not part of upstream MiniCPP.
 */

#ifndef SEQUENCECONSTRAINT_AMONG_NURSE_PROFILES_HPP
#define SEQUENCECONSTRAINT_AMONG_NURSE_PROFILES_HPP

#include <climits>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

enum class AmongNurseRunMode { One, All };

struct AmongNurseConfig {
   std::string profileId = "upstream_v1_1_positional";
   int width = 1;
   int modelMode = 1;
   int maxRebootDistance = INT_MAX;
   int refinementFactor = INT_MAX;
   int constraintSet = 1;
   int horizon = 40;
   int nodePriority = 0;
   int nodePriorityAggregateStrategy = 1;
   int candidatePriority = 0;
   int candidatePriorityAggregateStrategy = 1;
   bool useApproxEquiv = true;
   bool approxThenExact = true;
   int approxEquivMode = 0;
   int equivalenceThreshold = 3;
   int maxWorkConstraintPriority = 0;
   int minWorkConstraintPriority = 0;
   int weeklyWorkConstraintPriority = 0;
   bool sameMDD = true;
   AmongNurseRunMode runMode = AmongNurseRunMode::All;
   std::string schedulePath;
   bool verbose = false;

   int effectiveMaxRefinements() const
   {
      if (modelMode == 0) return 0;
      if (width <= 0 || refinementFactor <= 0) {
         throw std::invalid_argument("width and refinement factor must be positive");
      }
      const long long effective =
         static_cast<long long>(width) * refinementFactor;
      if (effective > INT_MAX) {
         throw std::invalid_argument(
            "width * refinement factor exceeds the MiniCPP int range");
      }
      return static_cast<int>(effective);
   }
};

inline const std::vector<std::string>& amongNurseProfileIds()
{
   static const std::vector<std::string> ids = {
      "classic",
      "haddock_2020_width64",
      "haddock_2022_lr_minpi_approx_exact",
      "haddock_2022_resw_first_exact",
      "haddock_legacy_project"
   };
   return ids;
}

inline AmongNurseConfig amongNurseProfile(const std::string& id)
{
   // Start from the defaults in the upstream v1.1 frontend.  A profile only
   // changes values for which its paper/artifact/legacy command gives a basis.
   AmongNurseConfig config;
   config.profileId = id;

   if (id == "classic") {
      config.width = 1;
      config.modelMode = 0;
      return config;
   }
   if (id == "haddock_2020_width64") {
      config.width = 64;
      config.modelMode = 1;
      config.maxRebootDistance = 0;
      config.refinementFactor = 5;
      return config;
   }
   if (id == "haddock_2022_lr_minpi_approx_exact") {
      config.width = 64;
      config.modelMode = 1;
      config.maxRebootDistance = 0;
      config.refinementFactor = 10;
      config.nodePriority = 1;
      config.candidatePriority = 3;
      config.useApproxEquiv = true;
      config.approxThenExact = true;
      return config;
   }
   if (id == "haddock_2022_resw_first_exact") {
      config.width = 64;
      config.modelMode = 1;
      config.maxRebootDistance = 0;
      config.refinementFactor = 10;
      config.nodePriority = 1;
      config.candidatePriority = 3;
      config.useApproxEquiv = false;
      config.approxThenExact = true; // inactive when useApproxEquiv is false
      config.maxWorkConstraintPriority = 1;
      config.minWorkConstraintPriority = 1;
      config.weeklyWorkConstraintPriority = 0;
      return config;
   }
   if (id == "haddock_legacy_project") {
      config.width = 64;
      config.modelMode = 1;
      config.maxRebootDistance = 5;
      config.refinementFactor = 10;
      config.nodePriority = 3;
      config.candidatePriority = 3;
      config.useApproxEquiv = true;
      config.approxThenExact = true;
      config.maxWorkConstraintPriority = 1;
      config.minWorkConstraintPriority = 1;
      config.weeklyWorkConstraintPriority = 0;
      return config;
   }
   throw std::invalid_argument("unknown amongNurse profile: " + id);
}

inline int parseAmongNurseInteger(const std::string& value,
                                  const std::string& option)
{
   std::size_t parsed = 0;
   int result = 0;
   try {
      result = std::stoi(value, &parsed);
   } catch (const std::exception&) {
      throw std::invalid_argument(option + " requires an integer: " + value);
   }
   if (parsed != value.size()) {
      throw std::invalid_argument(option + " requires an integer: " + value);
   }
   return result;
}

inline std::string requireAmongNurseValue(int argc, char* argv[], int& index,
                                          const std::string& option)
{
   if (index + 1 >= argc) {
      throw std::invalid_argument(option + " requires a value");
   }
   return argv[++index];
}

inline AmongNurseConfig parseAmongNurseNamedArgs(int argc, char* argv[])
{
   std::string profileId;
   for (int i = 1; i < argc; ++i) {
      if (std::string(argv[i]) == "--profile") {
         if (!profileId.empty()) {
            throw std::invalid_argument("--profile may be specified only once");
         }
         profileId = requireAmongNurseValue(argc, argv, i, "--profile");
      }
   }
   if (profileId.empty()) {
      throw std::invalid_argument("named CLI requires --profile PROFILE");
   }

   AmongNurseConfig config = amongNurseProfile(profileId);
   for (int i = 1; i < argc; ++i) {
      const std::string option = argv[i];
      if (option == "--profile") {
         ++i;
      } else if (option == "--class-id") {
         config.constraintSet = parseAmongNurseInteger(
            requireAmongNurseValue(argc, argv, i, option), option);
      } else if (option == "--horizon") {
         config.horizon = parseAmongNurseInteger(
            requireAmongNurseValue(argc, argv, i, option), option);
      } else if (option == "--run-mode") {
         const std::string value = requireAmongNurseValue(argc, argv, i, option);
         if (value == "one") config.runMode = AmongNurseRunMode::One;
         else if (value == "all") config.runMode = AmongNurseRunMode::All;
         else throw std::invalid_argument("--run-mode must be one or all");
      } else if (option == "--save-schedules") {
         config.schedulePath = requireAmongNurseValue(argc, argv, i, option);
      } else if (option == "--verbose") {
         config.verbose = true;
      } else {
         throw std::invalid_argument("unknown option: " + option);
      }
   }

   if (config.constraintSet < 1 || config.constraintSet > 3) {
      throw std::invalid_argument("--class-id must be 1, 2, or 3");
   }
   if (config.horizon < 30) {
      throw std::invalid_argument("--horizon must be at least 30");
   }
   if (!config.schedulePath.empty() &&
       config.runMode != AmongNurseRunMode::All) {
      throw std::invalid_argument(
         "--save-schedules is valid only with --run-mode all");
   }
   (void)config.effectiveMaxRefinements();
   return config;
}

inline int parseAmongNursePositionalInt(int argc, char* argv[], int index,
                                        const char* prefix, int fallback)
{
   const std::size_t prefixLength = std::strlen(prefix);
   if (argc <= index || std::strncmp(argv[index], prefix, prefixLength) != 0) {
      return fallback;
   }
   return std::atoi(argv[index] + prefixLength);
}

inline AmongNurseConfig parseAmongNursePositionalArgs(int argc, char* argv[])
{
   // Backward-compatible parser for the exact fixed-order upstream CLI.
   AmongNurseConfig config;
   config.profileId = "custom_positional_v1_1";
   config.width = parseAmongNursePositionalInt(argc, argv, 1, "-w", 1);
   config.modelMode = parseAmongNursePositionalInt(argc, argv, 2, "-m", 1);
   config.maxRebootDistance =
      parseAmongNursePositionalInt(argc, argv, 3, "-r", INT_MAX);
   config.refinementFactor =
      parseAmongNursePositionalInt(argc, argv, 4, "-i", INT_MAX);
   config.constraintSet = parseAmongNursePositionalInt(argc, argv, 5, "-c", 1);
   config.horizon = parseAmongNursePositionalInt(argc, argv, 6, "-h", 40);
   config.nodePriority = parseAmongNursePositionalInt(argc, argv, 7, "-n", 0);
   config.nodePriorityAggregateStrategy =
      parseAmongNursePositionalInt(argc, argv, 8, "-na", 1);
   config.candidatePriority =
      parseAmongNursePositionalInt(argc, argv, 9, "-d", 0);
   config.candidatePriorityAggregateStrategy =
      parseAmongNursePositionalInt(argc, argv, 10, "-ca", 1);
   config.useApproxEquiv =
      parseAmongNursePositionalInt(argc, argv, 11, "-a", 1) != 0;
   config.approxThenExact =
      parseAmongNursePositionalInt(argc, argv, 12, "-e", 1) != 0;
   config.approxEquivMode =
      parseAmongNursePositionalInt(argc, argv, 13, "-p", 0);
   config.equivalenceThreshold =
      parseAmongNursePositionalInt(argc, argv, 14, "-t", 3);
   config.maxWorkConstraintPriority =
      parseAmongNursePositionalInt(argc, argv, 15, "-maxP", 0);
   config.minWorkConstraintPriority =
      parseAmongNursePositionalInt(argc, argv, 16, "-minP", 0);
   config.weeklyWorkConstraintPriority =
      parseAmongNursePositionalInt(argc, argv, 17, "-wP", 0);
   config.sameMDD =
      parseAmongNursePositionalInt(argc, argv, 18, "-j", 1) != 0;
   const bool solveOne =
      parseAmongNursePositionalInt(argc, argv, 19, "-so", 0) != 0;
   config.runMode = solveOne ? AmongNurseRunMode::One : AmongNurseRunMode::All;

   if (config.constraintSet < 1 || config.constraintSet > 3) {
      throw std::invalid_argument("constraint set must be 1, 2, or 3");
   }
   if (config.horizon < 30) {
      throw std::invalid_argument("horizon must be at least 30");
   }
   (void)config.effectiveMaxRefinements();
   return config;
}

inline AmongNurseConfig parseAmongNurseArgs(int argc, char* argv[])
{
   if (argc >= 2 && std::strncmp(argv[1], "--", 2) == 0) {
      return parseAmongNurseNamedArgs(argc, argv);
   }
   return parseAmongNursePositionalArgs(argc, argv);
}

#endif
