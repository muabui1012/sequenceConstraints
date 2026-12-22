/*
 * SequenceConstraint project frontend for the vendored MiniCPP v1.1
 * sequenceNurse model.  The clean import is from the clean upstream v1.1 import.
 */

#ifndef SEQUENCECONSTRAINT_SEQUENCE_NURSE_PROFILES_HPP
#define SEQUENCECONSTRAINT_SEQUENCE_NURSE_PROFILES_HPP

#include <climits>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

enum class SequenceNurseRunMode { One, All };

struct SequenceNurseConfig {
   std::string profileId = "custom_positional_sequence_v1_1";
   int width = 1;
   int modelMode = 0;
   int maxRebootDistance = INT_MAX;
   int refinementFactor = INT_MAX;
   int nurses = 1;
   int horizon = 40;
   int nodePriority = 0;
   int nodePriorityAggregateStrategy = 1;
   int candidatePriority = 0;
   int candidatePriorityAggregateStrategy = 1;
   bool useApproxEquiv = true;
   bool approxThenExact = true;
   int approxEquivMode = 0;
   int equivalenceThreshold = 3;
   bool sameMDD = true;
   SequenceNurseRunMode runMode = SequenceNurseRunMode::One;
   std::string schedulePath;
   bool verbose = false;

   int effectiveMaxRefinements() const
   {
      if (modelMode == 0) return 0;
      if (width <= 0 || refinementFactor <= 0) {
         throw std::invalid_argument(
            "width and refinement factor must be positive");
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

inline const std::vector<std::string>& sequenceNurseProfileIds()
{
   static const std::vector<std::string> ids = {
      "classic",
      "haddock_2020_width64",
      "haddock_2022_lr_minpi_approx_exact",
      "haddock_2022_lr_minpi_exact_default_priority",
      "haddock_legacy_project_adapted"
   };
   return ids;
}

inline SequenceNurseConfig sequenceNurseProfile(const std::string& id)
{
   // Start with the MiniCPP v1.1 defaults used by amongNurse.  Only values
   // supported by the selected paper/artifact/legacy profile are changed.
   SequenceNurseConfig config;
   config.profileId = id;

   if (id == "classic") {
      config.width = 1;
      config.modelMode = 0;
      return config;
   }
   if (id == "haddock_2020_width64") {
      config.width = 64;
      config.modelMode = 4;
      config.maxRebootDistance = 0;
      config.refinementFactor = 5;
      return config;
   }
   if (id == "haddock_2022_lr_minpi_approx_exact") {
      config.width = 64;
      config.modelMode = 4;
      config.maxRebootDistance = 0;
      config.refinementFactor = 10;
      config.nodePriority = 1;
      config.candidatePriority = 3;
      config.useApproxEquiv = true;
      config.approxThenExact = true;
      return config;
   }
   if (id == "haddock_2022_lr_minpi_exact_default_priority") {
      config.width = 64;
      config.modelMode = 4;
      config.maxRebootDistance = 0;
      config.refinementFactor = 10;
      config.nodePriority = 1;
      config.candidatePriority = 3;
      config.useApproxEquiv = false;
      config.approxThenExact = true; // inactive when useApproxEquiv is false
      return config;
   }
   if (id == "haddock_legacy_project_adapted") {
      config.width = 64;
      config.modelMode = 4;
      config.maxRebootDistance = 5;
      config.refinementFactor = 10;
      config.nodePriority = 3;
      config.candidatePriority = 3;
      config.useApproxEquiv = true;
      config.approxThenExact = true;
      return config;
   }
   throw std::invalid_argument("unknown sequenceNurse profile: " + id);
}

inline int parseSequenceNurseInteger(const std::string& value,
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

inline std::string requireSequenceNurseValue(int argc, char* argv[], int& index,
                                             const std::string& option)
{
   if (index + 1 >= argc) {
      throw std::invalid_argument(option + " requires a value");
   }
   return argv[++index];
}

inline void validateSequenceNurseConfig(SequenceNurseConfig& config)
{
   if (config.modelMode != 0 && config.modelMode != 4) {
      throw std::invalid_argument(
         "sequenceNurse supports only mode 0 (Classic) and mode 4 "
         "(HADDOCK amongMDD2 decomposition); seqMDD modes 1-3 are disabled");
   }
   if (config.nurses <= 0) {
      throw std::invalid_argument("number of nurses must be positive");
   }
   if (config.horizon < 28) {
      throw std::invalid_argument("number of days must be at least 28");
   }
   if (!config.schedulePath.empty() &&
       config.runMode != SequenceNurseRunMode::All) {
      throw std::invalid_argument(
         "--save-schedules is valid only with --run-mode all");
   }
   (void)config.effectiveMaxRefinements();
}

inline SequenceNurseConfig parseSequenceNurseNamedArgs(int argc, char* argv[])
{
   std::string profileId;
   for (int i = 1; i < argc; ++i) {
      if (std::string(argv[i]) == "--profile") {
         if (!profileId.empty()) {
            throw std::invalid_argument("--profile may be specified only once");
         }
         profileId = requireSequenceNurseValue(argc, argv, i, "--profile");
      }
   }
   if (profileId.empty()) {
      throw std::invalid_argument("named CLI requires --profile PROFILE");
   }

   SequenceNurseConfig config = sequenceNurseProfile(profileId);
   bool hasNurses = false;
   bool hasDays = false;
   bool hasRunMode = false;
   for (int i = 1; i < argc; ++i) {
      const std::string option = argv[i];
      if (option == "--profile") {
         ++i;
      } else if (option == "-n" || option == "--nurses") {
         config.nurses = parseSequenceNurseInteger(
            requireSequenceNurseValue(argc, argv, i, option), option);
         hasNurses = true;
      } else if (option.size() > 2 && option.rfind("-n", 0) == 0 &&
                 option.rfind("--", 0) != 0) {
         config.nurses = parseSequenceNurseInteger(option.substr(2), "-n");
         hasNurses = true;
      } else if (option == "-d" || option == "--days" ||
                 option == "--horizon") {
         config.horizon = parseSequenceNurseInteger(
            requireSequenceNurseValue(argc, argv, i, option), option);
         hasDays = true;
      } else if (option.size() > 2 && option.rfind("-d", 0) == 0 &&
                 option.rfind("--", 0) != 0) {
         config.horizon = parseSequenceNurseInteger(option.substr(2), "-d");
         hasDays = true;
      } else if (option == "--run-mode") {
         const std::string value =
            requireSequenceNurseValue(argc, argv, i, option);
         if (value == "one") config.runMode = SequenceNurseRunMode::One;
         else if (value == "all") config.runMode = SequenceNurseRunMode::All;
         else throw std::invalid_argument("--run-mode must be one or all");
         hasRunMode = true;
      } else if (option == "--save-schedules") {
         config.schedulePath =
            requireSequenceNurseValue(argc, argv, i, option);
      } else if (option == "--verbose") {
         config.verbose = true;
      } else {
         throw std::invalid_argument("unknown option: " + option);
      }
   }

   if (!hasNurses) throw std::invalid_argument("named CLI requires -n NURSES");
   if (!hasDays) throw std::invalid_argument("named CLI requires -d DAYS");
   if (!hasRunMode) {
      throw std::invalid_argument("named CLI requires --run-mode one|all");
   }
   validateSequenceNurseConfig(config);
   return config;
}

inline int parseSequenceNursePositionalInt(int argc, char* argv[], int index,
                                           const char* prefix, int fallback)
{
   const std::size_t prefixLength = std::strlen(prefix);
   if (argc <= index || std::strncmp(argv[index], prefix, prefixLength) != 0) {
      return fallback;
   }
   return std::atoi(argv[index] + prefixLength);
}

inline SequenceNurseConfig parseSequenceNursePositionalArgs(int argc,
                                                             char* argv[])
{
   // Compatibility with the legacy fixed order: -w -m -n -d [-so].
   SequenceNurseConfig config;
   config.profileId = "custom_positional_sequence_v1_1";
   config.width = parseSequenceNursePositionalInt(argc, argv, 1, "-w", 1);
   config.modelMode = parseSequenceNursePositionalInt(argc, argv, 2, "-m", 0);
   config.nurses = parseSequenceNursePositionalInt(argc, argv, 3, "-n", 1);
   config.horizon = parseSequenceNursePositionalInt(argc, argv, 4, "-d", 40);
   const bool solveOne =
      parseSequenceNursePositionalInt(argc, argv, 5, "-so", 1) != 0;
   config.runMode = solveOne ? SequenceNurseRunMode::One
                             : SequenceNurseRunMode::All;
   validateSequenceNurseConfig(config);
   return config;
}

inline SequenceNurseConfig parseSequenceNurseArgs(int argc, char* argv[])
{
   if (argc >= 2 && std::strncmp(argv[1], "--", 2) == 0) {
      return parseSequenceNurseNamedArgs(argc, argv);
   }
   return parseSequenceNursePositionalArgs(argc, argv);
}

#endif
