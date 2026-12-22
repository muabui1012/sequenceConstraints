/* SequenceConstraint Sequence-N frontend helpers for pinned MiniCPP v1.1.
 * Included after the existing single-nurse model helpers in sequenceNurse.cpp.
 * No changes to the MiniCPP engine, profiles, or single-nurse search.
 */
#ifndef SEQUENCECONSTRAINT_SEQUENCE_NURSE_N_HPP
#define SEQUENCECONSTRAINT_SEQUENCE_NURSE_N_HPP

#include <array>
#include <limits>

const char* sequenceNurseNProtocol() { return "sequence-nurse-n-stdin-v1"; }

struct SequenceNurseNInstance {
   int nurses;
   int horizon;
   std::vector<std::vector<int>> hardDayOff; // 1-based dates, O=0 in C++.
   std::vector<std::array<int, 3>> demand;   // D/E/N minimum coverage.
};

int readSequenceNurseNInteger(std::istream& input, const std::string& field)
{
   std::string token;
   if (!(input >> token)) throw std::invalid_argument("missing " + field);
   if (token.empty() || token.find_first_not_of("0123456789") != std::string::npos) {
      throw std::invalid_argument(field + " requires a non-negative integer");
   }
   return parseSequenceNurseInteger(token, field);
}

SequenceNurseNInstance readSequenceNurseNInstance(std::istream& input)
{
   std::string protocol;
   if (!(input >> protocol) || protocol != sequenceNurseNProtocol()) {
      throw std::invalid_argument("unexpected Sequence-N instance protocol");
   }
   const int nurses = readSequenceNurseNInteger(input, "nurses");
   const int horizon = readSequenceNurseNInteger(input, "horizon");
   // Prevent int overflow in Factory::intVarArray and cumulative arrays.
   if (nurses < 2 || horizon < 28 ||
       static_cast<long long>(nurses) * horizon >= std::numeric_limits<int>::max()) {
      throw std::invalid_argument("Sequence-N requires N>=2, H>=28 and N*H within int range");
   }
   const int offCount = (horizon + 9LL) / 10;
   SequenceNurseNInstance instance{nurses, horizon, {}, {}};
   instance.hardDayOff.resize(nurses);
   for (auto& row : instance.hardDayOff) {
      row.reserve(offCount);
      int previous = 0;
      for (int i = 0; i < offCount; ++i) {
         const int day = readSequenceNurseNInteger(input, "hard day-off");
         if (day <= previous || day > horizon) {
            throw std::invalid_argument("hard day-off dates must be sorted, unique and within 1..H");
         }
         row.push_back(day);
         previous = day;
      }
   }
   instance.demand.resize(horizon);
   for (auto& day : instance.demand) {
      for (auto& count : day) {
         count = readSequenceNurseNInteger(input, "demand");
         if (count != nurses / 5) throw std::invalid_argument("demand must equal floor(N/5) for D/E/N");
      }
   }
   std::string extra;
   if (input >> extra) throw std::invalid_argument("trailing Sequence-N instance data");
   return instance;
}

SequenceNurseConfig parseSequenceNurseNArgs(int argc, char* argv[])
{
   // N/H come only from validated stdin. Named profiles keep their frozen settings.
   if ((argc != 4 && argc != 5) || std::string(argv[1]) != "--instance-stdin" ||
       std::string(argv[2]) != "--profile" ||
       (argc == 5 && std::string(argv[4]) != "--verbose")) {
      throw std::invalid_argument("usage: sequenceNurse --instance-stdin --profile ID [--verbose]");
   }
   auto config = sequenceNurseProfile(argv[3]);
   config.verbose = argc == 5;
   return config;
}

void postSequenceNurseNHardDayOff(CPSolver::Ptr cp, const Veci& variables,
                                 const SequenceNurseNInstance& instance)
{
   for (int nurse = 0; nurse < instance.nurses; ++nurse) {
      for (int day : instance.hardDayOff[nurse]) {
         cp->post(variables[nurse * instance.horizon + day - 1] == 0);
      }
   }
}

void postSequenceNurseNDemand(CPSolver::Ptr cp, const Veci& variables,
                             const SequenceNurseNInstance& instance,
                             const SequenceNurseConfig& config)
{
   for (int day = 0; day < instance.horizon; ++day) {
      if (config.verbose) std::cerr << "Sequence-N: posting demand day " << day + 1 << '\n';
      Veci column(instance.nurses, variables.get_allocator());
      for (int nurse = 0; nurse < instance.nurses; ++nurse) {
         column[nurse] = variables[nurse * instance.horizon + day];
      }
      // Day columns have a different variable order from the nurse rows.
      // Use a separate MDD per day; share its three demand constraints when
      // sameMDD is enabled, with the same profile settings and priority 0.
      auto shared = config.modelMode == 4 && config.sameMDD ? newSequenceMDD(cp, config) : nullptr;
      for (int shift = 1; shift <= 3; ++shift) {
         const SequenceSpec coverage{instance.nurses, instance.demand[day][shift - 1], instance.nurses, {shift}};
         if (config.modelMode == 0) addCumulativeSequence(cp, column, coverage);
         else addAmongSequence(cp, shared, column, coverage, config);
      }
      if (shared != nullptr) cp->post(shared);
   }
}

void postSequenceNurseNModel(CPSolver::Ptr cp, const Veci& variables,
                            const SequenceNurseNInstance& instance,
                            const SequenceNurseConfig& config)
{
   for (int nurse = 0; nurse < instance.nurses; ++nurse) {
      if (config.verbose) std::cerr << "Sequence-N: posting Sequence nurse " << nurse + 1 << '\n';
      Veci row(instance.horizon, variables.get_allocator());
      for (int day = 0; day < instance.horizon; ++day) {
         row[day] = variables[nurse * instance.horizon + day];
      }
      postNurseConstraints(cp, row, config);
   }
   postSequenceNurseNDemand(cp, variables, instance, config);
   // Match the existing MDD lifecycle: build on shift domains first, then
   // impose fixed dates through equality constraints and propagate them.
   postSequenceNurseNHardDayOff(cp, variables, instance);
}

bool postSequenceNurseNModelChecked(CPSolver::Ptr cp, const Veci& variables,
                                   const SequenceNurseNInstance& instance,
                                   const SequenceNurseConfig& config)
{
   volatile bool feasible = true;
#if defined(CPPFAIL)
   try {
      postSequenceNurseNModel(cp, variables, instance, config);
      cp->fixpoint();
   } catch (Status status) {
      if (status != Failure) throw;
      feasible = false;
   }
#else
   // The engine's posting failure is a longjmp, not a C++ exception. Keep
   // the silencer, solver and decision vector outside the jump scope.
   TRYFAIL
      try {
         postSequenceNurseNModel(cp, variables, instance, config);
         cp->fixpoint();
      } catch (...) {
         ptr = old; // Restore the failure handler before propagating an error.
         throw;
      }
   ONFAIL
      feasible = false;
   ENDFAIL
#endif
   return feasible;
}

void writeSequenceNurseNMetadata(const SequenceNurseNInstance& instance,
                                 const SequenceNurseConfig& config)
{
   const auto field = [](const char* key, const auto& value) {
      std::cout << '"' << key << "\" : " << value << '\n';
   };
   field("nvars", "null");
   field("nclauses", "null");
   field("time_kind", "wall");
   field("enumeration_complete", "false");
   field("nurses", instance.nurses);
   field("horizon", instance.horizon);
   field("minicpp_instance_protocol", sequenceNurseNProtocol());
   field("minicpp_shift_variables", static_cast<long long>(instance.nurses) * instance.horizon);
   field("hard_day_off_constraints", static_cast<long long>(instance.nurses) * instance.hardDayOff[0].size());
   field("demand_constraints", 3LL * instance.horizon);
   field("sequence_constraint_families", 7);
   if (config.modelMode == 4) {
      field("decomposed_among_constraints", (7LL * instance.horizon - 79) * instance.nurses);
      field("demand_among_constraints", 3LL * instance.horizon);
   } else {
      field("decomposed_among_constraints", "null");
      field("demand_among_constraints", "null");
   }
   field("haddock_profile", config.profileId);
   field("haddock_source", "minicpp_v1.1_58e42e4c060b");
   field("haddock_model_mode", config.modelMode);
   field("haddock_width", config.width);
   field("haddock_reboot_distance", config.maxRebootDistance);
   field("haddock_refinement_factor", config.refinementFactor);
   if (config.modelMode == 0) field("haddock_effective_max_refinements", "null");
   else field("haddock_effective_max_refinements", config.effectiveMaxRefinements());
   field("haddock_node_priority", config.nodePriority);
   field("haddock_node_priority_aggregate", config.nodePriorityAggregateStrategy);
   field("haddock_candidate_priority", config.candidatePriority);
   field("haddock_candidate_priority_aggregate", config.candidatePriorityAggregateStrategy);
   field("haddock_use_approx_equiv", config.useApproxEquiv ? 1 : 0);
   field("haddock_approx_then_exact", config.approxThenExact ? 1 : 0);
   field("haddock_approx_equiv_mode", config.approxEquivMode);
   field("haddock_equivalence_threshold", config.equivalenceThreshold);
   field("haddock_constraint_priority", 0);
   field("haddock_same_mdd", config.sameMDD ? 1 : 0);
   std::cout.flush(); // Preserve profile and source-model counts on timeout.
}

std::vector<std::vector<int>> searchSequenceNurseN(CPSolver::Ptr cp, const Veci& variables,
                                                  const SequenceNurseNInstance& instance)
{
   std::vector<std::vector<int>> firstSchedule;
   // Match the single-nurse frontend's row-major first-unbound/min-value search.
   DFSearch search(cp, [cp, &variables]() {
      var<int>::Ptr variable = nullptr;
      for (const auto& candidate : variables) {
         if (candidate->size() > 1) { variable = candidate; break; }
      }
      if (!variable) return Branches({});
      const int value = variable->min();
      std::function<void(void)> left = [=] { cp->post(variable == value); };
      std::function<void(void)> right = [=] { cp->post(variable != value); };
      return Branches({left, right});
   });
   search.onSolution([&]() {
      firstSchedule = scheduleValues(variables, instance.nurses, instance.horizon);
   });
   auto statistics = search.solve([](const SearchStatistics& current) {
      return current.numberOfSolutions() > 0;
   });
   if (firstSchedule.empty() && !statistics.getCompleted()) {
      throw std::runtime_error("Sequence-N search ended without a solution or completed proof");
   }
   return firstSchedule;
}

void writeSequenceNurseNResult(const std::vector<std::vector<int>>& firstSchedule, double elapsedMs)
{
   std::cout << std::fixed << std::setprecision(3)
             << "\"time_ms\" : " << elapsedMs << '\n'
             << "\"solns\" : " << (firstSchedule.empty() ? 0 : 1) << '\n'
             << "\"minicpp_status\" : " << (firstSchedule.empty() ? "infeasible" : "feasible") << '\n'
             << "\"schedule\" : ";
   if (firstSchedule.empty()) std::cout << "null";
   else writeSchedule(std::cout, firstSchedule);
   std::cout << std::endl;
}

void solveSequenceNurseN(CPSolver::Ptr cp, const SequenceNurseNInstance& instance,
                         SequenceNurseConfig config)
{
   config.nurses = instance.nurses;
   config.horizon = instance.horizon;
   validateSequenceNurseConfig(config);
   const auto start = std::chrono::steady_clock::now();
   auto variables = Factory::intVarArray(cp, instance.nurses * instance.horizon, 0, 3);
   writeSequenceNurseNMetadata(instance, config);
   ScopedCoutSilencer silencer(!config.verbose);
   const bool postingFeasible = postSequenceNurseNModelChecked(cp, variables, instance, config);
   std::vector<std::vector<int>> firstSchedule;
   if (postingFeasible) firstSchedule = searchSequenceNurseN(cp, variables, instance);
   const auto end = std::chrono::steady_clock::now();
   silencer.restore();
   writeSequenceNurseNResult(firstSchedule, std::chrono::duration<double, std::milli>(end - start).count());
}

#endif
