import { randomBytes, randomUUID } from "node:crypto";

// Standalone, fictitious installation. No production identities or keys.
export function example() {
  const key = () => randomBytes(16).toString("hex");
  const nodes = [2, 6];
  const targets = [49152, ...nodes];
  const sensor = (address) => ({
    modelId: "1100",
    bind: [1],
    subscribe: [],
    ...(address ? { publish: { address, index: 1 } } : {}),
  });
  return Buffer.from(
    JSON.stringify(
      {
        meshUUID: randomUUID(),
        meshName: "Lichtpfad Demo",
        netKeys: [{ index: 0, key: key() }],
        appKeys: [{ index: 1, boundNetKey: 0, key: key() }],
        groups: ["C000", "C001", "FEFF"].map((address) => ({ address })),
        scenes: [
          { number: "0003", name: "Abend", addresses: ["0002", "0006"] },
        ],
        nodes: nodes.map((n) => ({
          name: n === 2 ? "Demo rechts" : "Demo links",
          UUID: randomUUID(),
          deviceKey: key(),
          unicastAddress: "000" + n,
          elements: [
            {
              index: 0,
              models: [
                { modelId: "1000", subscribe: ["C000"], bind: [1] },
                { modelId: "130F", subscribe: ["C001"], bind: [1] },
              ],
            },
            { index: 1, models: [] },
            { index: 2, models: [sensor("C000")] },
            { index: 3, models: [sensor(n === 2 ? "C001" : null)] },
          ],
        })),
        steinel: {
          areas: [{ id: "area", name: "Demo Garage" }],
          zones: [{ id: "zone", areaId: "area", groupAddress: 49152 }],
          groupInfos: [
            {
              groupAddress: 49152,
              defaultSceneNumber: 3,
              presentAmbientLightLevelSensorId: "lux2",
            },
          ],
          nodeInfos: nodes.map((nodeAddress) => ({
            nodeAddress,
            zoneId: "zone",
            groupAddress: 49152,
            defaultSceneNumber: 3,
            presentAmbientLightLevelSensorId: "lux2",
          })),
          occupancySensors: nodes.map((n) => ({
            id: "motion" + n,
            elementAddress: n + 2,
            nodeAddress: n,
            enabled: true,
          })),
          presentAmbientLightLevelSensors: nodes.map((n) => ({
            id: "lux" + n,
            elementAddress: n + 3,
            nodeAddress: n,
            enabled: n === 2,
            ...(n === 2 ? { publicationGroupAddress: 49153 } : {}),
          })),
          profiles: targets.map((n) => ({
            id: "p" + n,
            name: "Abend",
            sceneNumber: 3,
          })),
          addressProfiles: targets.map((address) => ({
            profileId: "p" + address,
            address,
          })),
          lightingSettings: targets.map((n) => ({
            profileId: "p" + n,
            operatingMode: "FULL",
            mainLightLevel: 100,
            baseLightLevel: 10,
            mainLightTime: 120,
            baseLightTime: 300,
          })),
          brightnessSettings: targets.map((n) => ({
            profileId: "p" + n,
            minAmbientLuxLevel: 20,
            constantLightingControl: false,
            operationTime: false,
            startOperationTime: "17:00:00",
            endOperationTime: "08:00:00",
            savingMode: false,
            startSavingMode: "22:00:00",
            endSavingMode: "04:00:00",
          })),
        },
      },
      null,
      2,
    ),
  );
}

if (import.meta.main) process.stdout.write(example());
