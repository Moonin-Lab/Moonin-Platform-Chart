require 'minitest/autorun'
require 'open3'
require 'yaml'

class QueryAvailabilityRenderTest < Minitest::Test
  ROOT = File.expand_path('..', __dir__)

  def render(*overrides)
    stdout, stderr, status = Open3.capture3('helm', 'template', 'query-test', ROOT, *overrides)
    assert status.success?, stderr
    YAML.load_stream(stdout).compact.select { |doc| doc.dig('metadata', 'name') == 'query-test-query' }
  end

  def test_single_replica_remains_unchanged
    resources = render
    deployment = resources.find { |doc| doc['kind'] == 'Deployment' }
    assert_equal 1, deployment.dig('spec', 'replicas')
    assert_nil deployment.dig('spec', 'template', 'spec', 'topologySpreadConstraints')
    refute resources.any? { |doc| doc['kind'] == 'PodDisruptionBudget' }
  end

  def test_multiple_replicas_get_a_disruption_budget_and_node_spread
    resources = render('--set', 'moonin-ingestion-api.queryApi.replicaCount=2')
    deployment = resources.find { |doc| doc['kind'] == 'Deployment' }
    budget = resources.find { |doc| doc['kind'] == 'PodDisruptionBudget' }
    labels = deployment.dig('spec', 'selector', 'matchLabels')
    spread = deployment.dig('spec', 'template', 'spec', 'topologySpreadConstraints').first

    assert_equal 2, deployment.dig('spec', 'replicas')
    assert_equal 1, budget.dig('spec', 'maxUnavailable')
    assert_equal labels, budget.dig('spec', 'selector', 'matchLabels')
    assert_equal 'kubernetes.io/hostname', spread['topologyKey']
    assert_equal labels, spread.dig('labelSelector', 'matchLabels')
  end
end
